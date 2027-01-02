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

// Simulate GitHub state without any real network calls, account or API secret.
function queue() {
  const state = {
    issue:null, requests:[], keys:[], comments:[], blocked:false,
    failComment:false, failPatch:false, duplicate:false, race:false, owner:338260275
  };
  const env = { SITE_ISSUES_TOKEN:service, SUBMISSIONS:{limit:async ({key})=>{
    state.keys.push(key);
    return {success:!state.blocked};
  }}};
  const fakeGitHub = async (url, options) => {
    if (url.startsWith("https://api.crossref.org/works/")) {
      state.registry = {url, ...options};
      return new Response(null, {status:state.registryCode || 200});
    }
    state.requests.push({url,...options});
    assert.equal(options.headers.Authorization,"Bearer "+service);
    assert.equal(options.redirect,"error");
    if (url===api+"/user") return Response.json({id:state.owner});
    if (url.startsWith(api+"/search/issues?q=")) return Response.json({
      items:state.duplicate ? [{title:"[Uploading] 10.1000/test"}] : []
    });
    if (url===issuePath && options.method==="POST") {
      assert.equal(state.issue,null);
      state.issue = {state:"open", number:7, user:{id:338260275},...JSON.parse(options.body)};
      return Response.json(state.issue);
    }
    if (url===issuePath+"/7" && options.method==="GET") return Response.json(state.issue);
    if (url===issuePath+"/7/comments" && options.method==="POST") {
      if (state.failComment) throw Error("sensitive upstream message");
      state.comments.push(JSON.parse(options.body).body);
      if (state.race) state.issue.state="closed";
      return Response.json({id:state.comments.length});
    }
    if (url===issuePath+"/7" && options.method==="PATCH") {
      if (state.failPatch) return Response.json({}, {status:502});
      Object.assign(state.issue,JSON.parse(options.body));
      return Response.json(state.issue);
    }
    throw Error("unexpected GitHub request");
  };
  const send=async (item, receipt, path=receipt?"/7":"", ip="192.0.2.35") => {
    const headers = {"Content-Type":"application/json","CF-Connecting-IP":ip};
    if (receipt) headers.Authorization="Bearer "+receipt;
    const req = new Request("https://example.invalid/v1/anonymous"+path,{
      method:"POST",headers,body:JSON.stringify(item)
    });
    const before = state.requests.length;
    const res = await handle(req,env,fakeGitHub);
    assert.equal(res.headers.get("cache-control"),"no-store");
    const body = await res.json();
    assert(!JSON.stringify(body).includes(service));
    assert(!JSON.stringify(state.requests).includes(ip));
    assert(!JSON.stringify(state.keys).includes(ip));
    if (receipt) assert(!JSON.stringify(state.requests.slice(before)).includes(receipt));
    if (body.receipt) assert(!JSON.stringify(state.requests).includes(body.receipt));
    return {...body, code:res.status};
  };
  return {state,send};
}
const sha256 = value => createHash("sha256").update(value,"ascii").digest("hex");
const unwrap = issue => JSON.parse(issue.body.slice(8,-4));
const big = () => {
  const item=example("example.json");
  item.paper.observations=Array.from({length:260},(_,i)=>({
    ...item.paper.observations[0],id:"row"+i, locator:"Δ T, page 1 row "+i
  }));
  item.paper.dataset.sources[0].expected=260;
  return item;
};

test("anonymous issue has no linked contributor, no raw network address and only a receipt commitment", async () => {
  const receipts = new Set();
  for (const file of ["example.json","example-series.json"]) {
    const {state,send}=queue();
    const item=example(file);
    item.paper.title="Example ``` #3 ![image](https://example.test) α";
    if (file==="example-series.json") item.credit={agent:"tool",family:"family",version:"v1"};
    const result=await send(item);
    assert.equal(result.code,202);
    assert.equal(result.status,"queued");
    assert.equal(result.url,"https://github.com/"+repo+"/issues/7");
    assert.match(result.receipt,/^[a-f0-9]{64}$/);
    receipts.add(result.receipt);
    assert.deepEqual(unwrap(state.issue),{
      a4f_anonymous:{receipt_hash:sha256(result.receipt)},submission:item
    });
    assert.equal(state.issue.body.match(/```/g).length,2);
    assert(!state.issue.body.includes(result.receipt));
    assert(!state.issue.body.includes("github_id"));
    assert.equal(state.requests.length,3);
    assert.match(state.keys[0],/^anonymous:[0-9a-f]{64}$/);
  }
  assert.equal(receipts.size,2);
});

test("anonymous submissions screen input before any public writes", async () => {
  for (const modify of [
    p=>p.paper.rights="Prepared by @private",
    p=>p.paper.title="secret@example.org",
    p=>p.paper.authors="https://github.com/example",
    p=>p.paper.title="/home/example/path",
    p=>p.paper.dataset.source_url="https://example.org/file?token=123",
    p=>p.paper.dataset.source_url="file:///private/file",
    p=>p.credit.version="a".repeat(64),
    p=>p.credit.agent=service,
    p=>p.paper.doi="10.1000/injected?query",
    p=>p.paper.doi="10.0000/template",
    p=>p.paper.observations[1].id="sample1",
    p=>p.paper.observations[0].source_id="missing",
    p=>p.paper.observations[0].condition_id="missing",
    p=>p.paper.dataset.sources[0].expected=42,
    p=>p.paper.dataset.conditions.push(p.paper.dataset.conditions[0]),
    p=>p.a4f_anonymous={receipt_hash:"f".repeat(64)},
    p=>p.a4f_submitter=actor,
    p=>p.credit.contributor="private",
  ]) {
    const {state,send}=queue(), item=example("example.json");
    modify(item);
    assert.equal((await send(item)).code,422);
    assert.equal(state.requests.length,0);
  }
});

test("anonymous endpoint rejects credentials, malformed correction IDs, duplicate issues and abuse", async () => {
  const {state,send}=queue(), item=example("example.json");
  assert.equal((await send(item,token,"")).code,400);
  assert.equal((await send(item,undefined,"/7")).code,401);
  assert.equal((await send(item,token,"/7")).code,401);
  assert.equal((await send(item,undefined,"/0")).code,404);
  state.blocked=true;
  assert.equal((await send(item)).code,429);
  assert.equal((await send(item,undefined,"","192.0.2.18")).code,429);
  assert.notEqual(state.keys.at(-1),state.keys.at(-2));
  assert.equal(state.requests.length,0);
  state.blocked=false;
  state.owner=777;
  assert.equal((await send(item)).code,503);
  state.owner=338260275;
  state.duplicate=true;
  assert.equal((await send(item)).code,409);
  assert.equal(state.issue,null);
});

test("only a valid receipt can edit an open service-owned anonymous issue for that DOI", async () => {
  const {state,send}=queue(), item=example("example.json");
  const {receipt}=await send(item);
  item.paper.observations[1].value=1.4;
  assert.equal((await send(item,sha256(receipt))).code,403);
  assert.equal((await send(item,"a".repeat(64))).code,403);
  const original=state.issue;
  const before=state.requests.filter(r=>r.method!=="GET").length;
  for (const overrides of [
    {state:"closed"}, {state_reason:"reopened"}, {locked:true},
    {title:"[Paper] 10.1000/other"}, {user:{id:876}}, {pull_request:{}},
    {body:JSON.stringify({a4f_submitter:actor,submission:item})},
    {body:JSON.stringify(item)}, {body:"invalid"},
    {body:JSON.stringify({a4f_parts:[1],sha256:"f".repeat(64)})}
  ]) {
    state.issue={...original,...overrides};
    assert([403,409].includes((await send(item,receipt)).code));
  }
  assert.equal(state.requests.filter(r=>r.method!=="GET").length,before);
  state.issue=original;
  const revised=await send(item,receipt);
  assert.equal(revised.code,202);
  assert.equal(revised.receipt,receipt);
  assert.equal(state.requests.at(-1).method,"PATCH");
  assert.deepEqual(unwrap(state.issue).submission,item);
  assert.match(state.keys.at(-1),/^repair:/);
});

test("anonymous large upload, repair, reassembly and same-issue recovery after a transport failure", async () => {
  const {state,send}=queue(), item=big();
  state.failComment=true;
  const first=await send(item);
  assert.equal(first.code,502);
  assert.equal(first.error,"incomplete_upload");
  assert.equal(first.issue,7);
  const {receipt}=first;
  assert.match(receipt,/^[0-9a-f]{64}$/);
  assert.equal(state.issue.title,"[Uploading] 10.1000/test");
  assert.equal(JSON.parse(state.issue.body).a4f_anonymous.receipt_hash,sha256(receipt));
  state.failComment=false;
  const retry=await send(item,receipt);
  assert.equal(retry.code,202);
  assert.equal(state.issue.title,"[Paper] 10.1000/test");
  const manifest=JSON.parse(state.issue.body);
  assert.deepEqual(manifest.a4f_parts,[1,2,3]);
  const raw=state.comments.map(s=>s.slice(8,-4)).join("");
  assert.equal(manifest.sha256,sha256(raw));
  assert.equal(manifest.receipt_hash,sha256(receipt));
  assert.deepEqual(JSON.parse(raw),{a4f_anonymous:{receipt_hash:sha256(receipt)},submission:item});
  assert.equal((await send(item,"b".repeat(64))).code,403);
  assert.equal((await send(example("example.json"),receipt)).code,202);
  assert.equal(unwrap(state.issue).a4f_anonymous.receipt_hash,sha256(receipt));
  assert.equal(state.requests.filter(r=>r.url===issuePath && r.method==="POST").length,1);
  state.race=true;
  const prior=state.issue.body;
  assert.equal((await send(item,receipt)).code,409);
  assert.equal(state.issue.body,prior);
});

test("anonymous DOI preflight sends no secrets and blocks unregistered DOIs before GitHub", async () => {
  const {send, state} = queue();
  state.registryCode = 404;
  const item = example("example.json");
  const result = await send(item);
  assert.equal(result.code,422);
  assert.equal(result.error,"unregistered_doi");
  assert.equal(state.registry.method,"HEAD");
  assert.equal(state.registry.url,"https://api.crossref.org/works/10.1000%2Ftest");
  assert.deepEqual(Object.keys(state.registry.headers),["User-Agent"]);
  assert.equal(state.registry.body,undefined);
  assert.equal(state.requests.length,0);
  state.registryCode = 503;
  assert.equal((await send(item)).code,202);
});
