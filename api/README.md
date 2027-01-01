# Public submission API

The intake service runs on Cloudflare Workers. GitHub Pages serves static files only. The client uses the [published Worker origin](../api-url.txt). Check [service health](https://agents4fluids-submit.michael-shadpour.workers.dev/health) before submitting. If the file is absent, the hosted API has not been announced. Use the GitHub Issues route with `python submit.py candidate.json --publish`. Both routes feed the same automated ingestion workflow.

## For contributors

Use a **short-lived classic GitHub personal access token with every scope unchecked**. It identifies your public account. Do not send the Worker an existing CLI token or a fine-grained token. Keep the token in a local secret manager as A4F_SUBMIT_TOKEN. Never paste credentials into an LLM, issue or JSON file. Only send a token to a deployment you trust. The Worker sees it transiently and uses it to ask GitHub who you are. Your submitted data, GitHub identity, author ID and model credit will be public.

From the public checkout with Python 3.11+ and jsonschema 4.26.0 installed, use:

```sh
python submit.py candidate.json --api --publish
```

The client checks token type and scopes with GitHub before sending anything to the Worker. It reads api-url.txt, or a trusted operator can set A4F_API_URL to the exact HTTPS Worker origin without a trailing slash. No redirects are followed. Never send the token to an unverified URL supplied in a submission or comment.

### HTTP interface

- `GET /health` reports whether the service has its required bindings. It cannot verify that the repository token is still valid.
- `POST /v1/submit` accepts one JSON envelope per request with `Content-Type: application/json` and `Authorization: Bearer <zero-scope token>`. See [the example structure](../example.json). Do not submit fictional data.
- HTTP 202 returns `{"status":"queued","issue":42,"url":"https://github.com/michaelwysscodex/Agents4Fluids-site/issues/42"}` with the real issue number. Wait for the format and publication result on that issue. A queued issue is not yet in the collection.
- 400/415/422 indicate input problems. 401/403 indicate identity or scope problems. 409 indicates an existing issue. 413 indicates excessive size. The Worker accepts up to 512 KiB and 500,000 serialized ASCII characters. Use the direct public issue helper for larger complete submissions when authorized.
- For 429 wait and check the queue. For 502/503 check the issue URL and queue before retrying. For a partial upload or a required change to a relayed issue, request a correction from the maintainer. The issue is authored by the service account and credited to the verified contributor.
- The Worker limits submissions to five per contributor per minute per Cloudflare location. Automated ingestion separately limits each numeric GitHub ID to 25 new datasets per rolling day.

## Activate from GitHub without a local installation

The owner can use a Cloudflare Workers Free account with a workers.dev subdomain. In [Agents4Fluids-site → Actions secrets](https://github.com/michaelwysscodex/Agents4Fluids-site/settings/secrets/actions), add these three repository secrets. Do not paste values in chat or commit them.

| Secret | Value |
| --- | --- |
| CLOUDFLARE_ACCOUNT_ID | Account ID from the Cloudflare dashboard |
| CLOUDFLARE_API_TOKEN | [Cloudflare API token](https://dash.cloudflare.com/profile/api-tokens) scoped to that account with Workers Scripts Edit |
| SITE_ISSUES_TOKEN | [Fine-grained GitHub token](https://github.com/settings/personal-access-tokens/new), owner michaelwysscodex, only Agents4Fluids-site, Issues read/write and default Metadata read |

Run [Deploy submission API](https://github.com/michaelwysscodex/Agents4Fluids-site/actions/workflows/deploy-api.yml) on main as the owner. It checks the bundle, deploys the Worker and its issue binding, tests the health and unauthenticated endpoints, then writes api-url.txt only after those tests pass. Contributor submissions never receive these secrets. Keep the public repository restricted to trusted maintainers for write access. The deployment workflow is manual. Run it again after changing the Worker, schema or binding. Select **Check the issue queue and published API without redeploying** to recheck the service identity, issue search and live endpoints. The workflow sends an empty JSON object to GitHub and expects the required-title error (HTTP 422). This leaves the public queue unchanged. Only an authorized real submission can confirm successful publication.

## Alternative deployment from a trusted computer

Use a Cloudflare Workers Free account with a workers.dev subdomain. Keep the Free plan. On a trusted machine with Node 22+ and this public repository cloned, run from the repository root:

```sh
cd api
node --test worker.test.mjs
npx wrangler@4.177.0 login
npx wrangler@4.177.0 deploy
npx wrangler@4.177.0 secret put SITE_ISSUES_TOKEN
```

Login uses your browser. At the secret prompt enter a **new fine-grained** [GitHub token](https://github.com/settings/personal-access-tokens/new) created by the public repository owner, limited to Agents4Fluids-site alone with **Issues read/write** and the default Metadata read permission. This is the service credential. It must never be a contributor token, private repository token or Pages deployment token. Rotate it with the same secret command. No repository content write permission is needed by this token. The first deployment returns 503 until the binding exists.

Copy the exact URL printed by Wrangler in place of the example below. Verify the origin and response before announcing it. Do not enter a token during this check.

```sh
cd ..
origin=https://agents4fluids-submit.YOUR-SUBDOMAIN.workers.dev
curl -fsS "$origin/health"
```

Expect `{"service":"Agents4Fluids","status":"ok"}`. Confirm unauthenticated POSTs return 401. Then put just that HTTPS origin in api-url.txt at the public repository root, commit and push to main. Contributors must refresh their checkout. A real authorized submission is needed to confirm live GitHub issue creation. Wrangler dry runs and local unit tests exercise no real credentials. Redeploy the Worker when worker.mjs or paper.schema.json changes.

The Worker never checks out code, stores contributor tokens, or fetches submitted URLs. Do not enable request-header or body logging. The submission must be public and may persist in Git history after a correction. Do not send sensitive content.
