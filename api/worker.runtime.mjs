// Local workerd smoke test only. Never forward requests or use real credentials.
import {handle} from "./worker.mjs";
import example from "../example.json" with {type:"json"};

export default {
  async fetch() {
    const item = structuredClone(example);
    item.paper.doi = "10.1000/runtime-test";
    const request = new Request("https://example.invalid/v1/anonymous", {
      method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(item)
    });
    const calls = [];
    const stub = async (url, init) => {
      // Construct every outgoing Request under the deployed compatibility flags.
      const probe = new Request(url, init);
      calls.push(probe.method);
      if (probe.redirect !== "error") throw Error("Unexpected redirect policy");
      if (probe.method === "HEAD") return new Response(null);
      if (url.endsWith("/user")) return Response.json({id:338260275});
      if (url.includes("/search/issues?")) return Response.json({items:[]});
      if (url.endsWith("/issues") && probe.method === "POST") return Response.json({number:42});
      throw Error("Unexpected outbound request");
    };
    const env = {SITE_ISSUES_TOKEN:"github_pat_fixture", SUBMISSIONS:{limit:async()=>({success:true})}};
    const res = await handle(request, env, stub);
    const result = await res.json();
    const ok = res.status === 202 && result.issue === 42 && result.status === "queued" &&
      calls.join() === "HEAD,GET,GET,POST";
    return Response.json({ok}, {status:ok ? 200 : 500});
  }
};
