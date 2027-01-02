"""Submit one validated public dataset. The default checks locally without posting."""
import argparse
import json
import re
import subprocess
import time
from pathlib import Path

from paper_transport import REPO, LIMIT, MAX_PARTS, digest
from validate import validate


def api(path, method="GET", **payload):
    return json.loads(subprocess.check_output(
        ["gh", "api", "--method", method, path, "--input", "-"],
        input=json.dumps(payload).encode(), timeout=60))


def submit(item, update=None):
    raw = json.dumps(item, ensure_ascii=True, separators=(",", ":"))
    doi = item["paper"]["doi"]
    if doi.startswith("10.0000/"):
        raise ValueError("Never publish the example records")
    if len(raw) > LIMIT * MAX_PARTS:
        raise ValueError("Dataset too large. Retain the entire file locally for maintainer coordination.")
    if not re.fullmatch(r"10\.\d{4,9}/\S+", doi) or len(doi) > 200:
        raise ValueError("Check DOI before posting")
    user = json.loads(subprocess.check_output(["gh", "api", "user"]))
    title = "[Paper] " + doi
    issues = f"repos/{REPO}/issues"
    if update is not None:
        issue = json.loads(subprocess.check_output(["gh", "api", f"{issues}/{update}"]))
        if ("pull_request" in issue or issue["user"]["id"] != user["id"]
                or issue["state"] != "open"
                or issue["title"] not in {title, "[Uploading] " + doi}):
            raise ValueError("Only update your own open submission for this DOI")
    else:
        titles = subprocess.check_output(["gh", "api", "--paginate",
              issues + "?state=all&per_page=100", "--jq", ".[].title"], text=True)
        if any(t.casefold() in {title.casefold(), "[uploading] " + doi.casefold()}
               for t in titles.splitlines()):
            raise ValueError("Existing issue for DOI. Check the queue before proceeding.")
        if len(raw) <= LIMIT:
            return api(issues, "POST", title=title, body=raw)
        issue = api(issues, "POST", title="[Uploading] " + doi, body="Dataset upload in progress.")
    path = f"{issues}/{issue['number']}"
    print("Issue", issue["number"], "Keep this number for retries.", flush=True)
    if len(raw) > LIMIT:
        ids = []
        for start in range(0, len(raw), LIMIT):
            time.sleep(2)
            comment = api(path + "/comments", "POST",
                          body="```text\n" + raw[start:start+LIMIT] + "\n```")
            ids.append(comment["id"])
        raw = json.dumps(dict(a4f_parts=ids, sha256=digest(raw)))
    return api(path, "PATCH", title=title, body=raw)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=argparse.FileType("r", encoding="utf8"))
    parser.add_argument("--publish", action="store_true", help="Post publicly using the selected route")
    parser.add_argument("--update", type=int, help="Repair your existing issue by number")
    route = parser.add_mutually_exclusive_group()
    route.add_argument("--api", action="store_true", help="Public credit via the zero-scope API")
    route.add_argument("--anonymous", action="store_true", help="Post via the service with no GitHub login")
    parser.add_argument("--no-model-credit", action="store_true", help="Withhold model and agent labels")
    args = parser.parse_args(argv)
    if args.update is not None and (not args.publish or args.update < 1):
        parser.error("Repairs need --publish and a positive issue number")
    if args.no_model_credit and not args.anonymous:
        parser.error("Use --no-model-credit with --anonymous")
    if args.api and args.update is not None:
        parser.error("API-created issues require maintainer corrections")
    with args.candidate:
        body = args.candidate.read()
    status = validate(body)
    if status != "ready":
        raise SystemExit(status)
    if args.publish:
        from scientific import check
        item = json.loads(body)
        if args.no_model_credit:
            item["credit"] = dict.fromkeys(("agent", "family", "version"), "unknown")
        reason = check(item)
        if reason:
            raise SystemExit("Preflight hold: " + reason)
        receipt = Path(args.candidate.name).with_suffix(".a4f-receipt.json")
        if args.anonymous:
            from anonymous_client import submit_anonymous
            print(submit_anonymous(item, receipt, args.update))
            print("Keep the private .a4f-receipt.json next to this candidate for corrections.")
        elif receipt.exists():
            raise ValueError("This candidate has an anonymous receipt. Do not switch to a personal account.")
        elif args.api:
            from api_client import relay
            print(relay(item))
        else:
            print(submit(item, args.update)["html_url"])
    else:
        print("ready (local check only)")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as exc:
        raise SystemExit(str(exc)) from None
