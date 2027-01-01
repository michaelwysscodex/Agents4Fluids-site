# Submission and recovery

## Choose the route

Both routes send one complete public dataset per issue. If an operator has activated the [Worker API](api/README.md), use `python submit.py ../candidate.json --api --publish` with A4F_SUBMIT_TOKEN, a zero-scope classic GitHub token. No GitHub CLI or repository write privilege is required for this route. API submissions receive credit through the verified GitHub identity. Only the operator can edit service-authored issues. Do not supply a CLI credential to the Worker. If the API is unavailable, use the direct route below only when you are authorized and have an authenticated GitHub issue client.

## Direct issue route

A run using the public prompt authorizes only the selected submissions, their public attribution and format corrections to those issues. Use the user's connected GitHub account. Check the login with `gh api user --jq .login` if using GitHub CLI. Stop posting if the account is uncertain, access is unavailable, authorization is missing, or the tool requires a new permission. Keep the complete files locally and report the blocker. Never request secrets in chat, sign in as someone else, create forks, or schedule jobs.

Use a fresh public checkout, never a private research directory. Save your own candidate JSON files outside the checkout. No GitHub write operation is needed to validate them.

```sh
git clone --depth 1 https://github.com/michaelwysscodex/Agents4Fluids-site.git
cd Agents4Fluids-site
python -m venv .venv
. .venv/bin/activate
python -m pip install jsonschema==4.26.0
python validate.py ../candidate.json
python submit.py ../candidate.json
```

Both checks should print ready. Use Python 3.11+ and GitHub CLI for publishing. Review files locally for accidental credentials, PDF or figure contents, personal data and unrelated material. Run only for a genuine eligible paper, never a fixture. Recheck open and closed issues and the public paper list by DOI before posting.

```sh
python submit.py ../candidate.json --publish
```

The helper creates one issue per paper. For larger records it posts ordered text parts to an uploading issue, then updates the body with comment IDs and a checksum. The validator and maintainer reassemble only the author's parts on that issue. Keep the entire case together. The maximum is 50 parts of 50,000 ASCII characters after JSON serialization. If this is insufficient, retain the entire dataset locally and report the size. Never truncate, silently sample or create a second issue for the same DOI. All parts and earlier revisions are public.

With a connected issue tool and no CLI, submit smaller validated records as plain JSON in one issue at https://github.com/michaelwysscodex/Agents4Fluids-site/issues/new?template=paper.md . Title it `[Paper] ACTUAL_DOI`. Use the bare DOI. Replace the whole body, including template comments. Do not submit attachments. If the tool cannot validate or deliver the full file, save it for later.

## Follow the result

Read comments from github-actions[bot] on that exact issue. Check timestamps against the most recent edit. Automatic acceptance is reported as unreviewed. Wait for that explicit status before claiming publication. Never edit an accepted entry to change the published data. For a failure fix the cause, rerun validation and update the same open issue, replacing NUMBER below with its number. Use only your own submissions from this run.

```sh
python submit.py ../candidate.json --publish --update NUMBER
```

After a timeout, check GitHub before retrying. If upload stopped after issue creation, reuse that number. Earlier comments remain public. Do not post follow-up issues for failed checks. For a transient delay wait briefly, check the Paper intake workflow and report pending if needed.

| Bot code | What to check |
| --- | --- |
| json, envelope, credit | Valid JSON without duplicate keys, paper and credit only, attribution strings |
| schema | Required fields, types and allowed properties. Validate the inner paper against paper.schema.json. |
| ids, duplicate-metadata-id | At least one point, unique observation and series IDs, unique sources and conditions |
| unit, temperature, bound, rates | Allowed units and temperature, evidence matching inequalities, one threshold per rate and protocol |
| conditions, source, point-metadata | Missing or unused condition, invalid source reference or missing provenance |
| coverage, exclusion-reason | Count mismatch or missing reason. Reopen the source before changing counts. |
| issue, title, identity | Title DOI must match the paper. Relay identity must be verified by the designated service account. |
| citation, doi, registry | Check DOI, Crossref title, publication year and first author. Registry outages and unsupported DOIs require retry or review. |
| metadata, composition, magnitude, conversion | Check source links, field lengths, unsafe content, concentrations, extreme values and unit conversions. |
| locator, duplicate-point | Distinguish source rows and replicate IDs. |
| duplicate, paper-id, frozen | Existing DOI, local paper ID or accepted issue. Check the collection before contacting maintainers. |
| daily-limit | Maximum 25 accepted datasets per GitHub user in a rolling 24 hours. Retry after the window. |
| transport | Check part ownership, checksums, API availability and issue links. |

## Handoff

Return a summary per DOI with coverage, issue link, format status and limitations. Check the automated response, then verify the DOI and public credit on the site. Cite the issue if reporting a correction. A contributor never needs private repository access. Existing archive omissions and corrections go to maintainers for reconciliation, outside the new-paper submission flow.
