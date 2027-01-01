// Public intake only. No access to an archive, deployment token or contributor repository.
import schema from "../paper.schema.json" with { type: "json" };

const repo = "michaelwysscodex/Agents4Fluids-site";
const issues = `/repos/${repo}/issues`;
const owner = 338260275;
const maxBytes = 512 * 1024;
const partSize = 50_000;
const github = "https://api.github.com";
const json = (status, data) => Response.json(data, {
  status, headers: { "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff" }
});
const fail = (status, error) => { throw json(status, { error }); };
const object = v => v !== null && typeof v === "object" && !Array.isArray(v);

// Implement the subset used by this repository. Scientific checks run in Actions.
function matches(v, rule) {
  if (rule.anyOf) return rule.anyOf.some(r => matches(v, r));
  if (rule.enum) return rule.enum.includes(v);
  switch (rule.type) {
    case "object":
      return object(v) && rule.required.every(k => Object.hasOwn(v, k)) &&
        Object.entries(v).every(([k,x]) => Object.hasOwn(rule.properties, k) && matches(x, rule.properties[k]));
    case "array":
      return Array.isArray(v) && v.length >= (rule.minItems ?? 0) && v.every(x => matches(x, rule.items));
    case "string":
      return typeof v === "string" && (!rule.pattern || new RegExp(rule.pattern).test(v));
    case "integer":
      return Number.isSafeInteger(v) && v >= (rule.minimum ?? -Infinity);
    case "number":
      return Number.isFinite(v) && v > (rule.exclusiveMinimum ?? -Infinity) && v <= (rule.maximum ?? Infinity);
    case "null": return v === null;
    default: return false;
  }
}

async function candidate(request) {
  if (request.headers.get("content-type")?.split(";")[0].trim().toLowerCase() !== "application/json")
    fail(415, "json_required");
  if (Number(request.headers.get("content-length")) > maxBytes) fail(413, "too_large");
  if (!request.body) fail(400, "empty");
  const reader = request.body.getReader();
  const decoder = new TextDecoder("utf-8", {fatal:true});
  let bytes = 0, raw = "", item;
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      bytes += value.byteLength;
      if (bytes > maxBytes) {
        reader.cancel();
        fail(413, "too_large");
      }
      raw += decoder.decode(value, {stream:true});
    }
    item = JSON.parse(raw + decoder.decode());
  } catch (e) {
    if (e instanceof Response) throw e;
    fail(400, "invalid_json");
  }
  if (!object(item) || Object.keys(item).length !== 2 || !matches(item.paper, schema) ||
      !object(item.credit) || Object.keys(item.credit).length !== 3 ||
      !["agent","family","version"].every(k => typeof item.credit[k] === "string" &&
        item.credit[k].trim() === item.credit[k] && item.credit[k].length > 0 && item.credit[k].length <= 80))
    fail(422, "schema");
  const { doi, observations, series } = item.paper;
  if (doi.length > 200 || doi.startsWith("10.0000/") ||
      !/^10\.\d{4,9}\/[a-z0-9._;():/+%-]+$/i.test(doi) || (!observations.length && !series.length))
    fail(422, "invalid_paper");
  return item;
}

async function gh(fetcher, path, token, method = "GET", data) {
  const response = await fetcher(github + path, {
    method, redirect: "error",
    headers: {
      "User-Agent": "Agents4Fluids-public-intake",
      Authorization: "Bearer " + token,
      Accept: "application/vnd.github+json",
      "Content-Type": "application/json",
    },
    body: data === undefined ? undefined : JSON.stringify(data),
    signal: AbortSignal.timeout(15000),
  });
  if (response.status === 401 && token.startsWith("ghp_")) fail(401, "invalid_identity");
  if (response.status === 429 || (response.status === 403 && response.headers.get("x-ratelimit-remaining") === "0"))
    fail(429, "github_limit");
  if (!response.ok) fail(502, "github_unavailable");
  return response;
}

async function identify(fetcher, token) {
  if (!/^ghp_[A-Za-z0-9]{36,255}$/.test(token)) fail(401, "identity_token_required");
  const response = await gh(fetcher, "/user", token);
  // Missing is different from blank. Never treat an unrecognized token as scope-free.
  if (response.headers.get("x-oauth-scopes") !== "") fail(403, "zero_scope_required");
  const { id, login, type } = await response.json();
  if (type !== "User" || !Number.isSafeInteger(id) || id < 1 || typeof login !== "string" ||
      !/^[A-Za-z0-9][A-Za-z0-9-]{0,38}$/.test(login)) fail(401, "invalid_identity");
  return { id, login };
}

async function enqueue(fetcher, serviceToken, doi, raw) {
  const api = async (path, method, data) => (await gh(fetcher, path, serviceToken, method, data)).json();
  const actor = await api("/user");
  if (actor.id !== owner) fail(503, "check_queue_identity");
  const title = "[Paper] " + doi;
  const uploading = "[Uploading] " + doi;
  const query = encodeURIComponent(`repo:${repo} is:issue in:title "${doi}"`);
  const results = await api("/search/issues?q=" + query);
  if (results.incomplete_results) fail(503, "search_unavailable");
  if (results.items.some(i => [title, uploading].some(t => i.title.toLowerCase() === t.toLowerCase())))
    fail(409, "duplicate_doi");

  const small = raw.length <= partSize;
  const issue = await api(issues, "POST", small ? {title, body:raw} :
    {title:uploading, body:"Public dataset upload in progress."});
  const number = issue.number;
  if (!Number.isSafeInteger(number) || number < 1) fail(502, "check_queue");
  const url = `https://github.com/${repo}/issues/${number}`;
  if (!small) {
    const path = issues + "/" + number;
    try {
      const checksum = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(raw));
      const sha256 = Array.from(new Uint8Array(checksum), x => x.toString(16).padStart(2, "0")).join("");
      const ids = [];
      for (let offset=0; offset<raw.length; offset += partSize) {
        const body = "```text\n" + raw.slice(offset, offset+partSize) + "\n```";
        const part = await api(path + "/comments", "POST", {body});
        if (!Number.isSafeInteger(part.id) || part.id < 1) fail(502, "bad_part");
        ids.push(part.id);
      }
      await api(path, "PATCH", {title, body: JSON.stringify({a4f_parts:ids, sha256})});
    } catch {
      return json(502, {error:"incomplete_upload", issue:number, url});
    }
  }
  return json(202, {issue:number, url, status:"queued"});
}

export async function handle(request, env, fetcher=fetch) {
  try {
    const path = new URL(request.url).pathname;
    const ready = env.SITE_ISSUES_TOKEN?.startsWith("github_pat_") && env.SUBMISSIONS?.limit;
    if (path === "/health" && request.method === "GET")
      return json(ready ? 200 : 503, {service:"Agents4Fluids", status:ready ? "ok" : "unconfigured"});
    if (path !== "/v1/submit") fail(404, "not_found");
    if (request.method !== "POST") fail(405, "post_required");
    if (!ready) fail(503, "unconfigured");
    const token = request.headers.get("authorization")?.match(/^Bearer (\S+)$/i)?.[1] ?? "";
    if (!token.startsWith("ghp_")) fail(401, "identity_token_required");
    const item = await candidate(request);
    const submitter = await identify(fetcher, token);
    if (!(await env.SUBMISSIONS.limit({key:"user:" + submitter.id})).success)
      fail(429, "slow_down");

    const body = JSON.stringify({a4f_submitter:submitter, submission:item});
    if (body.includes(token) || body.includes(env.SITE_ISSUES_TOKEN) ||
        /gh[pousr]_|github_pat_|-----BEGIN [A-Z ]*PRIVATE KEY|Bearer\s+[\w.-]{12,}|[\w.+-]+@[\w.-]+\.[a-z]{2,}/i.test(body))
      fail(422, "possible_sensitive_data");
    // ASCII preserves the checksum and prevents mentions, embeds and fenced-code injection.
    const raw = body.replace(/[^\x20-\x7e]|[@#<>`!]/g,
      c => "\\u" + c.charCodeAt(0).toString(16).padStart(4, "0"));
    if (raw.length > partSize * 10) fail(413, "too_large");
    return await enqueue(fetcher, env.SITE_ISSUES_TOKEN, item.paper.doi, raw);
  } catch (error) {
    // Never echo GitHub responses, user input or authentication headers.
    return error instanceof Response ? error : json(502, {error:"upstream_failure"});
  }
}

export default { fetch: (request, env) => handle(request, env) };
