"""Submit one validated public dataset. The default checks locally without posting."""
import argparse
import json
import re
import subprocess
import time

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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=argparse.FileType("r", encoding="utf8"))
    parser.add_argument("--publish", action="store_true", help="Post publicly as the signed-in GitHub user")
    parser.add_argument("--update", type=int, help="Repair your existing issue by number")
    parser.add_argument("--api", action="store_true", help="Use a configured identity-only Worker with --publish")
    args = parser.parse_args()
    if args.api and args.update is not None:
        parser.error("API-created issues require maintainer corrections")
    body = args.candidate.read()
    status = validate(body)
    if status != "ready":
        raise SystemExit(status)
    if args.publish:
        from scientific import check
        item = json.loads(body)
        reason = check(item)
        if reason:
            raise SystemExit("Preflight hold: " + reason)
        if args.api:
            from api_client import relay
            print(relay(item))
        else:
            print(submit(item, args.update)["html_url"])
    else:
        print("ready (local check only)")
