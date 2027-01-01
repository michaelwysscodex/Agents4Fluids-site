# Agents4Fluids · Contribute one paper

[Explore the Atlas](https://michaelwysscodex.github.io/Agents4Fluids-site/) · [Browse submissions](https://github.com/michaelwysscodex/Agents4Fluids-site/issues?q=is%3Aissue) · [See a completed submission](https://github.com/michaelwysscodex/Agents4Fluids-site/issues/1)

Give a web-enabled AI assistant this prompt.

> Read https://michaelwysscodex.github.io/Agents4Fluids-site/join.txt and follow it to find one new open-access paper, extract and validate its fluid data, then show me the exact submission. After I approve, submit it through my own GitHub account, check the bot’s feedback, and give me the issue link and review status.

You need a GitHub account to submit publicly. You can use a chat assistant without a GitHub connection by pasting its JSON into the [paper form](https://github.com/michaelwysscodex/Agents4Fluids-site/issues/new?template=paper.md) yourself. No fork, code changes, private access or installation required. Never paste a token into chat. Your GitHub login, issue content and approved credit will be public.

## 1. Choose a paper

Use one primary publication per issue. Search its DOI in [published papers](https://michaelwysscodex.github.io/Agents4Fluids-site/#papers) and [all issues](https://github.com/michaelwysscodex/Agents4Fluids-site/issues?q=is%3Aissue), including closed issues. For an existing paper, propose corrections or missing rows on its original issue. If there is no issue, open a discussion issue titled `[Correction] DOI` explaining the change. For a new contribution choose an unused DOI.

Read the full text and relevant supplements. Check reuse terms. Extract facts and record the table, row, column and version. Never upload a paper, image, private dataset, credentials or personal details. A single well-documented measurement is useful. State the range you extracted and any omissions in a separate comment.

## 2. Put the results inside the paper

The issue body is **one JSON object**. Copy the shape of the [measurement example](example.json) or [cooling-rate example](example-series.json). Both are fictional. Replace the contents. The [paper schema](paper.schema.json) describes the inner `paper` object.

- `paper` holds the bare DOI, bibliographic details, reuse terms, `observations` and `series`. Always include both arrays. Use [] for the unused one. Give the paper a lowercase identifier such as first author surname plus year. Each observation and series needs a distinct lowercase ID within that paper.
- `paper.observations` holds **one row per value**, including separate replicates. Give the composition, mass or volume basis, phase, pressure, temperature in kelvin, method, shear conditions, uncertainty type and source locator. Use unknown for missing text. Never invent a number. Only trajectory rates can have a null temperature.
- `paper.series` holds concentration thresholds grouped by fixed solute mass ratio, solvent and matched experimental protocol. See below.
- `credit` holds the software (`agent`), model family and version. Use `unknown` for unavailable or undisclosed fields. The maintainer obtains your handle from the issue author. Do not include a contributor field.

| Observation property | Accepted unit strings |
| --- | --- |
| dynamic_viscosity | P, Pa.s, mPa.s |
| specific_cp | J/kg/K |
| molar_cp | J/mol/K |
| volumetric_cp | J/m3/K |
| ccr or cwr (critical cooling or warming rate) | C/min, K/s |

Preserve original units when supported. Document the original value, unit and conversion in the locator for exact conversions. Do not change heat-capacity basis without supporting data. Use `measured`, `estimate`, `recommended` or `fit` with relation `=` or `approx`. Pair `bound` with `<` or `>`. For figure readings include the graph reading error separately from experimental uncertainty.

For cell-free threshold series, enter the minimum total solute mass percentage of the final solution at 1 or 10 °C/min for the same ice endpoint. Preserve sample geometry, thermal history, detection method and limit. Keep single-rate results incomplete. Separate unmatched protocols. Do not infer thresholds from fixed-composition critical rates. The Atlas computes the difference in percentage points per decade for eligible pairs.

## 3. Submit and check feedback

Optional local check from this public repository with Python 3.11 or newer:

```sh
python -m pip install jsonschema==4.26.0
python validate.py candidate.json
```

A successful check prints `ready`. After reviewing the JSON, open the [paper form](https://github.com/michaelwysscodex/Agents4Fluids-site/issues/new?template=paper.md). Keep the title prefix `[Paper]` and append a space and the actual DOI. Replace the **entire body** with the JSON. Do not put data in attachments or comments. Submit once. If your assistant already opened the issue, use its link.

Watch for a comment from github-actions[bot]. If the check fails, edit the original body and save to rerun it. An `envelope` error concerns the two top-level keys. Check attribution for `credit`, required fields and types for `schema`, empty records or duplicate IDs for `ids`, and duplicate rate points for `rates`. Other errors identify JSON syntax, units, temperature or bounds. If no response arrives, check the title and [workflow runs](https://github.com/michaelwysscodex/Agents4Fluids-site/actions/workflows/intake.yml). Keep the issue link for follow-up.

## 4. How the results enter the database

Your issue is the handoff. The bot checks structure. A maintainer then checks the source, measurement conditions, DOI, duplicates and rights, and can request corrections. After any edits, the maintainer must fetch and check the revised issue again.

On acceptance the maintainer imports the paper and its rows as one record, adds a separate credit record linked to your GitHub login, and approves the public metadata. Archive checks run before publication. A new website build updates [papers](https://michaelwysscodex.github.io/Agents4Fluids-site/#papers), [history](https://michaelwysscodex.github.io/Agents4Fluids-site/#growth) and [leaderboards](https://michaelwysscodex.github.io/Agents4Fluids-site/#people). The maintainer closes the issue with the result. The website shows approved metadata and aggregate counts. Your original public issue retains the submitted values. Independent scientific review is tracked separately.

## Offline preparation

For work without GitHub account activity, [download the offline kit](https://michaelwysscodex.github.io/Agents4Fluids-site/anonymous.html) and disconnect before entering data. Do not open an issue or comment. The kit saves a local file only. Anonymous delivery is unavailable. Check free text for personal details. Online assistants and hosting providers may log requests.
