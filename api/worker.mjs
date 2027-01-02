// Public intake only. No access to an archive, deployment token or contributor repository.
import schema from "../paper.schema.json" with { type: "json" };

const repo = "michaelwysscodex/Agents4Fluids-site";
const issues = `/repos/${repo}/issues`;
const owner = 338260275;
const maxBytes = 512 * 1024;
const partSize = 50_000;
const github = "https://api.github.com";
const hex = bytes => Array.from(bytes, x => x.toString(16).padStart(2, "0")).join("");
const digest = async text => hex(new Uint8Array(
  await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text))
));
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
  if (doi.startsWith("10.0000/") || doi.includes("..") || doi.includes("//") ||
      !/^10\.\d{4,9}\/[a-z0-9._;():/-]{1,180}$/i.test(doi) || (!observations.length && !series.length))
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

// Keep invalid inventories out of the public queue. Actions repeats these checks
// as well as the citation, unit and scientific checks for every submission.
function inventory({dataset, observations, series}) {
  const {conditions, sources} = dataset;
  const used = new Set();
  const known = new Set(conditions.map(c => c.id));
  const remaining = new Map(sources.map(s => [s.id, s.expected - s.excluded]));
  if (known.size !== conditions.length || remaining.size !== sources.length ||
      new Set([...observations, ...series].map(p => p.id)).size !== observations.length + series.length)
    fail(422, "duplicate_id");
  function point(p) {
    if (!known.has(p.condition_id) || !(remaining.get(p.source_id) > 0)) fail(422, "coverage");
    used.add(p.condition_id);
    remaining.set(p.source_id, remaining.get(p.source_id) - 1);
  }
  observations.forEach(point);
  for (const group of series) group.thresholds.forEach(point);
  if (known.size !== used.size || [...remaining.values()].some(n => n !== 0))
    fail(422, "coverage");
}

function protect(item, env, anonymous) {
  const body = JSON.stringify(item);
  if (body.includes(env.SITE_ISSUES_TOKEN) || (body.includes("@") && /[\w.+-]@[\w.-]+\.[a-z]{2,}/i.test(body)) ||
      /gh[pousr]_|github_pat_|-----BEGIN [A-Z ]*PRIVATE KEY|Bearer\s+[\w.-]{12,}|[?&](?:access_token|token|x-amz-signature|signature|api_key)=|\b(?:sk-(?:proj-)?|AKIA)[a-z0-9_-]{20,}/i.test(body))
    fail(422, "possible_sensitive_data");
  if (!anonymous) return;
  // A best-effort check, not a guarantee of anonymity. Free text is public.
  if (/@|%40|\b(?:file|javascript):|\bgithub\.com\b|[\\/]Users[\\/]|\/home\/|\b[a-f\d]{64}\b|[\u202a-\u202e\u2066-\u2069]/i.test(body))
    fail(422, "possible_sensitive_data");
  let source;
  try { source = new URL(item.paper.dataset.source_url); } catch { fail(422, "source_url"); }
  if (source.protocol !== "https:" || !source.hostname.includes(".") || source.username || source.password)
    fail(422, "source_url");
  inventory(item.paper);
}

// Send only a DOI to the registry. The full scientific check in Actions still
// applies if the registry is temporarily unreachable or rate limited.
async function preflightDoi(fetcher, doi) {
  let response;
  try {
    response = await fetcher("https://api.crossref.org/works/" + encodeURIComponent(doi), {
      method: "HEAD", redirect: "error", signal: AbortSignal.timeout(6000),
      headers: {"User-Agent":"Agents4Fluids-public-intake/1"}
    });
  } catch { return; }
  if (response.status === 404) fail(422, "unregistered_doi");
}

async function limitAnonymous(request, env, repair) {
  // Cloudflare supplies this header at the edge. Only a rotating digest is used
  // by the rate limiter. No network identifiers go to the issue or receipt.
  const ip = request.headers.get("CF-Connecting-IP") || "unavailable";
  const bucket = await digest(Math.floor(Date.now()/3600000) + "/" + ip);
  const key = (repair ? "repair:" : "anonymous:") + bucket;
  if (!(await env.SUBMISSIONS.limit({key})).success) fail(429, "slow_down");
}

function editable(issue, number, title, uploading, hash) {
  if (issue.number !== number || issue.user?.id !== owner || issue.pull_request ||
      issue.state !== "open" || issue.state_reason || issue.closed_at || issue.locked ||
      ![title, uploading].includes(issue.title)) fail(409, "not_editable");
  // Never take an authorization decision from a comment, even on a multipart
  // issue. The service writes the commitment directly in the issue body.
  let envelope;
  try {
    const text = issue.body.trim();
    envelope = JSON.parse(text.startsWith("```json\n") && text.endsWith("\n```") ? text.slice(8,-4) : text);
  } catch { fail(403, "invalid_receipt"); }
  const commitment = Array.isArray(envelope?.a4f_parts)
    ? envelope.receipt_hash : envelope?.a4f_anonymous?.receipt_hash;
  if (envelope?.a4f_submitter || envelope?.credit || envelope?.paper || commitment !== hash) fail(403, "invalid_receipt");
}

async function enqueue(fetcher, serviceToken, doi, raw, receipt, hash, update) {
  const api = async (path, method, data) => (await gh(fetcher, path, serviceToken, method, data)).json();
  const actor = await api("/user");
  if (actor.id !== owner) fail(503, "check_queue_identity");
  const title = "[Paper] " + doi;
  const uploading = "[Uploading] " + doi;
  const small = raw.length <= partSize;
  const body = receipt ? "```json\n" + raw + "\n```" : raw;
  const partial = hash ? JSON.stringify({a4f_anonymous:{receipt_hash:hash}}) : "Public dataset upload in progress.";
  let number = update;
  let original;
  if (number) {
    original = await api(issues + "/" + number);
    editable(original, number, title, uploading, hash);
  } else {
    const query = encodeURIComponent(`repo:${repo} is:issue in:title "${doi}"`);
    const results = await api("/search/issues?q=" + query);
    if (results.incomplete_results) fail(503, "search_unavailable");
    if (results.items.some(i => [title, uploading].some(t => i.title.toLowerCase() === t.toLowerCase())))
      fail(409, "duplicate_doi");
    const issue = await api(issues, "POST", small ? {title, body} : {title:uploading, body:partial});
    number = issue.number;
    if (!Number.isSafeInteger(number) || number < 1) fail(502, "check_queue");
  }
  const path = issues + "/" + number;
  const result = {issue:number, url:`https://github.com/${repo}/issues/${number}`, receipt};
  if (small && update) await api(path, "PATCH", {title, body});
  if (!small) {
    try {
      const sha256 = await digest(raw);
      const ids = [];
      for (let offset=0; offset<raw.length; offset += partSize) {
        const body = "```text\n" + raw.slice(offset, offset+partSize) + "\n```";
        const part = await api(path + "/comments", "POST", {body});
        if (!Number.isSafeInteger(part.id) || part.id < 1) fail(502, "bad_part");
        ids.push(part.id);
      }
      if (update) {
        const current = await api(path);
        editable(current, number, title, uploading, hash);
        if (current.body !== original.body) fail(409, "issue_changed");
      }
      const manifest = {a4f_parts:ids, sha256, receipt_hash:hash};
      await api(path, "PATCH", {title, body:JSON.stringify(manifest)});
    } catch (e) {
      if (e instanceof Response && [403,409].includes(e.status)) throw e;
      // Let an anonymous submitter resume on this exact issue with the receipt.
      return json(502, {error:"incomplete_upload", ...result});
    }
  }
  return json(202, {status:"queued", ...result});
}

export async function handle(request, env, fetcher=fetch) {
  try {
    const path = new URL(request.url).pathname;
    const ready = env.SITE_ISSUES_TOKEN?.startsWith("github_pat_") && env.SUBMISSIONS?.limit;
    if (path === "/health" && request.method === "GET")
      return json(ready ? 200 : 503, {service:"Agents4Fluids", status:ready ? "ok" : "unconfigured"});
    const anonymous = path.match(/^\/v1\/anonymous(?:\/([1-9][0-9]{0,14}))?$/);
    if (!anonymous && path !== "/v1/submit") fail(404, "not_found");
    if (request.method !== "POST") fail(405, "post_required");
    if (!ready) fail(503, "unconfigured");
    const token = request.headers.get("authorization")?.match(/^Bearer (\S+)$/i)?.[1] ?? "";
    const update = anonymous?.[1] ? Number(anonymous[1]) : undefined;
    if (anonymous) {
      if (update && !/^[0-9a-f]{64}$/.test(token)) fail(401, "receipt_required");
      if (!update && request.headers.has("authorization")) fail(400, "omit_authorization");
      await limitAnonymous(request, env, update);
    } else if (!token.startsWith("ghp_")) fail(401, "identity_token_required");
    const item = await candidate(request);
    protect(item, env, anonymous);
    let receipt, hash, envelope;
    if (anonymous) {
      receipt = update ? token : hex(crypto.getRandomValues(new Uint8Array(32)));
      hash = await digest(receipt);
      envelope = {a4f_anonymous:{receipt_hash:hash}, submission:item};
    } else {
      const submitter = await identify(fetcher, token);
      if (!(await env.SUBMISSIONS.limit({key:"user:" + submitter.id})).success)
        fail(429, "slow_down");
      envelope = {a4f_submitter:submitter, submission:item};
    }
    // ASCII preserves the checksum and prevents mentions, embeds and fenced-code injection.
    const raw = JSON.stringify(envelope).replace(/[^\x20-\x7e]|[@#<>`!]/g,
      c => "\\u" + c.charCodeAt(0).toString(16).padStart(4, "0"));
    if (raw.length > partSize * 10) fail(413, "too_large");
    if (anonymous && !update) await preflightDoi(fetcher, item.paper.doi);
    return await enqueue(fetcher, env.SITE_ISSUES_TOKEN, item.paper.doi, raw, receipt, hash, update);
  } catch (error) {
    // Never echo GitHub responses, user input or authentication headers.
    return error instanceof Response ? error : json(502, {error:"upstream_failure"});
  }
}

export default { fetch: (request, env) => handle(request, env) };
