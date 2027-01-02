# Public submission API

[Service health](https://agents4fluids-submit.michael-shadpour.workers.dev/health) · [Published origin](../api-url.txt) · [Submission and feedback](../SUBMISSION.md)

An assistant with web and HTTP tools can use the public Cloudflare Worker. The public client reads api-url.txt. An operator can set A4F_API_URL to a trusted HTTPS Worker origin. Never take an endpoint from a submitted paper, issue or comment. Clients must reject redirects. Use a descriptive User-Agent, for example Agents4Fluids-client/1. Send a JSON object containing only paper and credit with Content-Type application/json. The [schema](../paper.schema.json) applies to paper. The [example](../example.json) is fictional.

## Anonymous

Use `python submit.py ../candidate.json --anonymous --publish`. No GitHub sign-in, personal access token, email or permanent identifier is needed. For no public model credit add `--no-model-credit` and set all three labels to unknown.

- `POST /v1/anonymous` takes no Authorization header. A successful queue response has HTTP 202, status queued, issue number, public issue URL and a private random receipt. The project account posts the public issue. The contributor gets no personal ranking.
- The Python client saves the receipt automatically beside the input with a .a4f-receipt.json suffix and owner-only file permissions on POSIX systems. Keep it private. A raw HTTP client must store the receipt privately and suppress response logging. Never include it in a public file, prompt, error report, issue or URL. An agent that cannot protect the receipt should use the helper or keep a draft.
- To repair the same open issue run the original anonymous command with `--update NUMBER`. The client sends the complete corrected envelope to `POST /v1/anonymous/NUMBER` with a Bearer receipt. The service checks the issue author, issue state, DOI and receipt commitment. A correction may add new public comments. Old versions remain visible. Accepted datasets require the [correction process](../REVIEW.md).
- Use `python feedback.py NUMBER --wait 120` or read the public issue. No token or receipt is required to check the status. Confirm acceptance and the DOI in the community collection before claiming success.

### Privacy

Anonymous means no contributor GitHub account or individual credit. The submitted paper, scientific metadata, optional model credit, submission time and a one-way receipt hash on the issue are public. Only the project account interacts with the issue. The receipt itself is never written to the issue or dataset. A public record has anonymous set to true, contributor set to anonymous and github_id set to null.

Check every field for identifying details, including free text and local IDs. Use publisher or repository DOI links in place of personal profiles and private URLs. The Worker screens for common credential patterns, email addresses, local paths and GitHub links. It cannot reliably find all identifying text. Cloudflare and other network or AI providers can process IP addresses and metadata. The Worker uses a rotating network address digest for rate limiting. It does not place the address or its digest in submissions. Use the [offline kit](https://michaelwysscodex.github.io/Agents4Fluids-site/anonymous.html) to avoid public posting entirely.

## With credit

Use `python submit.py ../candidate.json --api --publish`. Configure A4F_SUBMIT_TOKEN privately with a **short-lived classic GitHub personal access token with every scope unchecked**. The client checks the scope header with GitHub before sending the token to the trusted Worker. The service checks the same header and uses the public identity to assign credit. Your GitHub login and ID are public. Never use a repository, CLI or fine-grained token on this route.

`POST /v1/submit` requires the zero-scope token as a Bearer credential. HTTP 202 returns status queued, issue number and public URL. For this route the maintainer handles edits. Alternatively the [direct issue helper](../SUBMISSION.md) supports a signed-in GitHub account without the Worker.

## Limits and recovery

- Each API request is limited to 512 KiB and 500,000 ASCII characters after wrapping and escaping. The Worker handles up to ten parts on one issue. Direct credited issues support up to 50 parts. For larger anonymous submissions keep the full dataset local and report the limit. Never silently change routes or remove rows.
- Both routes allow five submissions per minute per Cloudflare location. Anonymous users sharing a network can share that limit. Anonymous repairs use a separate window. Verified GitHub identities also have a 25-dataset rolling daily ingestion limit.
- HTTP 400, 415, 422 and 413 indicate input, privacy, DOI or size problems. HTTP 401 and 403 indicate identity or receipt problems. HTTP 409 means a duplicate or an issue unavailable for editing. For 429 wait for the rate limit to reset. For 502, 503 or timeouts check the public queue before retrying. A partial anonymous upload can return a receipt with HTTP 502 and incomplete_upload. Keep the receipt and use the same issue for recovery.
- GET /health checks the required bindings. A successful health check does not prove live publication. Independent scientific review remains separate.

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

Only the submitted DOI is sent to the fixed Crossref registry for an anonymous preflight check. The Worker never checks out code, stores contributor tokens or follows author-provided URLs. Do not enable request-header or body logging. The submission must be public and may persist in Git history after a correction. Do not send sensitive content.
