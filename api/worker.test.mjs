import assert from "node:assert/strict";
import test from "node:test";
import {createHash} from "node:crypto";
import {readFileSync} from "node:fs";
import {handle} from "./worker.mjs";

// Inert placeholders. All network requests in this file go through the stub.
const token = "ghp_" + "a".repeat(36);
const service = "github_pat_" + "test";
const actor = {login:"actor", id:8732};
const api = "https://api.github.com";
const repo = "michaelwysscodex/Agents4Fluids-site";
const issuePath = api + "/repos/" + repo + "/issues";
const workerURL = "https://example.invalid/v1/submit";
const example = file => {
  const item = JSON.parse(readFileSync(new URL("../"+file, import.meta.url)));
  item.paper.doi = "10.1000/test";
  return item;
};

async function run(options={}) {
  const { payload=example("example.json"), identity=token, scope="",
          owner=338260275, duplicate=false, allowed=true, failPart=false } = options;
  const env = { SITE_ISSUES_TOKEN:service, SUBMISSIONS:{
    limit: async ({key})=>({success:key === "user:"+actor.id && allowed})
  }};
  const request = new Request(workerURL, {
    method:"POST",
    headers: { Authorization:"Bearer "+identity, "Content-Type":"application/json" },
    body: JSON.stringify(payload)
  });
  const calls = [], writes = [];
  const fetcher = async (url, options) => {
    calls.push({url, ...options});
    const login = url === api+"/user";
    if (login && options.headers.Authorization === "Bearer "+token) {
      return Response.json({...actor, type:"User"}, {
        headers: scope === null ? {} : {"x-oauth-scopes":scope}
      });
    }
    if (login) return Response.json({id:owner});
    if (url.startsWith(api+"/search/issues?"))
      return Response.json({items:duplicate ? [{title:"[Paper] 10.1000/TEST"}] : []});
    writes.push({url, method:options.method, data:JSON.parse(options.body)});
    if (url === issuePath+"/7/comments") {
      if (failPart) throw Error("not safe to return");
      return Response.json({id:writes.length});
    }
    return Response.json({number:7});
  };
  const response = await handle(request, env, fetcher);
  const body = await response.json();
  for (const [i,call] of calls.entries()) {
    assert.equal(call.redirect, "error");
    assert.equal(call.headers.Authorization, "Bearer "+(i ? service : token));
    if (!i) assert.equal(call.url, api+"/user");
    if (call.body) {
      assert(!call.body.includes(token));
      assert(!call.body.includes(service));
    }
  }
  assert(!JSON.stringify(body).includes(token));
  return {status:response.status, body, calls, writes};
}

test("health reveals no secrets and fails closed when unconfigured", async () => {
  const health = new Request("https://example.invalid/health");
  assert.equal((await handle(health, {})).status, 503);
  const response = await handle(health, {SITE_ISSUES_TOKEN:service, SUBMISSIONS:{limit(){}}});
  assert.deepEqual(await response.json(), {service:"Agents4Fluids",status:"ok"});
});

test("valid queue uses verified identity and fixed public issue endpoint", async () => {
  for (const source of ["example.json","example-series.json"]) {
    const payload = example(source);
    const {status, body, writes} = await run({payload});
    assert.equal(status,202);
    assert.deepEqual(body,{issue:7,url:"https://github.com/"+repo+"/issues/7",status:"queued"});
    assert.equal(writes.length,1);
    assert.equal(writes[0].url,issuePath);
    assert.equal(writes[0].data.title,"[Paper] 10.1000/test");
    assert.deepEqual(JSON.parse(writes[0].data.body), {a4f_submitter:actor,submission:payload});
  }
});

test("insufficient authority, duplicate, or privileged PAT never queues", async () => {
  for (const [options, expected] of [
    [{identity:service},401], [{scope:"repo"},403], [{scope:null},403],
    [{owner:0},503], [{duplicate:true},409], [{allowed:false},429],
  ]) {
    const {status,writes} = await run(options);
    assert.equal(status,expected);
    assert.equal(writes.length,0);
  }
});

test("invalid, oversized, forged or sensitive submissions never queue", async () => {
  for (const [mutate, expected] of [
    [p=>p.paper.doi="10.0000/example",422],
    [p=>p.credit.contributor="other",422],
    [p=>p.paper.title=token,422],
    [p=>p.a4f_submitter={},422],
    [p=>delete p.paper.dataset,422],
    [p=>p.paper.title="x".repeat(524289),413],
  ]) {
    const payload=example("example.json");
    mutate(payload);
    const {status,writes} = await run({payload});
    assert.equal(status,expected);
    assert.equal(writes.length,0);
  }
});

test("multipart issue reassembles exactly with matching digest", async () => {
  const payload=example("example.json");
  payload.paper.title="é".repeat(18000);
  const {status,writes} = await run({payload});
  assert.equal(status,202);
  assert.equal(writes[0].data.title,"[Uploading] 10.1000/test");
  assert.equal(writes.at(-1).method,"PATCH");
  const manifest=JSON.parse(writes.at(-1).data.body);
  const raw=writes.slice(1,-1).map(w=>w.data.body.slice(8,-4)).join("");
  assert.deepEqual(manifest.a4f_parts,[2,3,4]);
  assert.equal(manifest.sha256,createHash("sha256").update(raw,"ascii").digest("hex"));
  assert.deepEqual(JSON.parse(raw),{a4f_submitter:actor,submission:payload});
  const failure=await run({payload,failPart:true});
  assert.equal(failure.status,502);
  assert.equal(failure.body.error,"incomplete_upload");
  assert.equal(failure.body.issue,7);
  assert.equal(failure.writes.at(-1).method,"POST");
});
