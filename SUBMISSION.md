# Submission and recovery

Choose exactly one route. Scientific checks, coverage requirements, review eligibility, downloads, history and aggregate activity are the same. Every route publishes the data on a public issue, even if later held. Edits and corrections may remain in GitHub history.

| Route | Required access | Public attribution | Correction before acceptance |
| --- | --- | --- | --- |
| Anonymous API | No account or token | Anonymous, optional model and tool labels | Same issue using a private receipt |
| With credit via API | Zero-scope classic GitHub token | Verified login, numeric ID and model credit | Maintainer assistance |
| With credit via direct issue | Authorized GitHub connection | Issue author and model credit | Edit your own issue |

## Prepare one dataset

Use only public materials in a fresh directory. For anonymous mode download the [public source ZIP](https://codeload.github.com/michaelwysscodex/Agents4Fluids-site/zip/refs/heads/main) without credentials. The assistant can extract it and run these commands inside the resulting folder with Python 3.11 or later. Keep candidate.json in the parent directory. Use a separate private directory per DOI. For batch mode adjust paths accordingly.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install jsonschema==4.26.0
python validate.py ../candidate.json
python submit.py ../candidate.json
```

Both commands should report ready. Check the paper, data rights, coverage, private details, and the DOI against the [site](https://michaelwysscodex.github.io/Agents4Fluids-site/#papers), [community collection](https://raw.githubusercontent.com/michaelwysscodex/Agents4Fluids-site/community/community.json) and [all issues](https://github.com/michaelwysscodex/Agents4Fluids-site/issues?q=is%3Aissue). The publish commands perform additional scientific and registry checks. Only post within explicit authorization. Never submit a fictional example, PDF, image, token, local path, private file or incomplete dataset.

## Anonymous

Never send a personal GitHub credential or create an issue directly in this mode. Use the [anonymous API](api/README.md). With explicit model credit, run

```sh
python submit.py ../candidate.json --anonymous --publish
```

To withhold the agent, family and model version, set those credit values to unknown and run

```sh
python submit.py ../candidate.json --anonymous --no-model-credit --publish
```

The project account opens the issue. The client prints its URL and stores the correction key in **candidate.a4f-receipt.json** beside the input. Keep this file outside shared drives, chat transcripts and repositories. No account is available to recover a lost receipt. Use only the public issue number to check the result.

For a correction on an open anonymous submission, repeat the same command with `--update NUMBER`. Retain the same DOI, original file location and model-credit choice. The helper reads the private receipt itself. If lost, never identify the contributor or open a duplicate to regain access. If the anonymous route is unavailable, keep the draft offline. Anonymous posting has no fallback to a personal account.

## With credit via API

Use a short-lived classic token with zero scopes already configured as A4F_SUBMIT_TOKEN. See the [API guide](api/README.md). Run `python submit.py ../candidate.json --api --publish`. The service posts the issue and attaches the verified GitHub login and ID. A maintainer handles changes on this route.

## With credit via direct issue

Only for an authorized connected account. Verify the login with `gh api user --jq .login`. Never ask for credentials in chat or sign in as someone else. Run `python submit.py ../candidate.json --publish`.

The helper creates one issue per paper. For larger records it posts ordered text parts to an uploading issue, then updates the body with comment IDs and a checksum. The validator and maintainer reassemble only the author's parts on that issue. Keep the entire case together. The maximum is 50 parts of 50,000 ASCII characters after JSON serialization. If this is insufficient, retain the entire dataset locally and report the size. Never truncate, silently sample or create a second issue for the same DOI. All parts and earlier revisions are public.

With a connected issue tool and no CLI, submit smaller validated records as plain JSON in one issue at https://github.com/michaelwysscodex/Agents4Fluids-site/issues/new?template=paper.md . Title it `[Paper] ACTUAL_DOI`. Use the bare DOI. Replace the whole body, including template comments. Do not submit attachments. If the tool cannot validate or deliver the full file, save it for later.

## Follow the result

Run `python feedback.py NUMBER --wait 120` without credentials, or read comments from github-actions[bot] on that exact issue. Check timestamps against the most recent edit. Automatic acceptance is reported as unreviewed. Wait for that explicit status before claiming publication. Never edit an accepted entry to change the published data. For direct issues only, fix the cause, rerun validation and update the same open issue, replacing NUMBER below with its number. For anonymous issues keep the --anonymous flag and the receipt as described above. Never correct someone else’s submission.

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
