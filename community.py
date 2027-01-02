"""Validate untrusted public issues and publish only immutable, unreviewed datasets."""
from datetime import datetime, timezone, timedelta
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

from paper_transport import assemble, REPO

OWNER = 338260275
LOGIN = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}")


def gh(path):
    return json.loads(subprocess.check_output(["gh", "api", path], timeout=30))


def screen(issue, *, lookup=None, account=gh):
    """Return a constant status and, only if eligible, the original validated snapshot."""
    from scientific import check
    from validate import validate, unique, number
    if (issue.get("state") != "open" or "pull_request" in issue
            or not issue["title"].startswith("[Paper] ")):
        return "issue", None
    raw = issue.get("body") or ""
    manifest = (json.loads(raw, object_pairs_hook=unique)
                if raw.startswith('{"a4f_parts":') else None)
    body = assemble(issue).strip()
    if body.startswith("```json") and body.endswith("```"):
        body = body[7:-3].strip()
    item = json.loads(body, object_pairs_hook=unique, parse_constant=number, parse_float=number)
    actor = issue["user"]
    if actor["type"] != "User" or type(actor["id"]) is not int or actor["id"] <= 0:
        return "identity", None
    anonymous = isinstance(item, dict) and "a4f_anonymous" in item
    if manifest is not None:
        allowed = {"a4f_parts", "sha256"}
        if anonymous:
            allowed.add("receipt_hash")
        if set(manifest) != allowed:
            return "identity", None
    if anonymous:
        # Only this service can accept a submission without GitHub credit.
        # Proof for pending corrections belongs on the issue, never in the dataset.
        relay = item["a4f_anonymous"]
        if (actor["id"] != OWNER or set(item) != {"a4f_anonymous", "submission"}
                or not isinstance(relay, dict) or set(relay) != {"receipt_hash"}
                or not isinstance(relay["receipt_hash"], str)
                or not re.fullmatch("[0-9a-f]{64}", relay["receipt_hash"])
                or (manifest is not None and manifest["receipt_hash"] != relay["receipt_hash"])):
            return "identity", None
        item = item["submission"]
    elif isinstance(item, dict) and "a4f_submitter" in item:
        # Only the configured service account can relay identity. Verify the
        # stable ID against GitHub so a display name alone never grants credit.
        if actor["id"] != OWNER or set(item) != {"a4f_submitter", "submission"}:
            return "identity", None
        relay = item["a4f_submitter"]
        if not isinstance(relay, dict) or not LOGIN.fullmatch(relay.get("login", "")):
            return "identity", None
        actor = account("users/" + relay["login"])
        if (type(relay.get("id")) is not int or actor["id"] != relay["id"] or
                actor["login"] != relay["login"] or actor["type"] != "User"):
            return "identity", None
        item = item["submission"]
    if not LOGIN.fullmatch(actor["login"]):
        return "identity", None
    status = validate(json.dumps(item, allow_nan=False))
    if status != "ready":
        return status, None
    if issue["title"][8:].strip().casefold() != item["paper"]["doi"].casefold():
        return "title", None
    hold = check(item, lookup=lookup)
    if hold:
        return hold, None
    identity = (dict(contributor="anonymous", github_id=None, anonymous=True) if anonymous
                else dict(contributor=actor["login"].lower(), github_id=actor["id"]))
    return "ready", dict(**item, **identity, issue=issue["number"], status="unreviewed")


def topic(paper):
    props = {row["property"] for row in paper["observations"]}
    if paper["series"]:
        return "Concentration thresholds"
    if "dynamic_viscosity" in props:
        return "Viscosity"
    if any(p.endswith("_cp") for p in props):
        return "Heat capacity"
    return "Critical rates"


def add(record, entries, published, now):
    """No in-place mutation until all collection-level checks have passed."""
    p = record["paper"]
    doi = p["doi"].casefold()
    if any(e["issue"] == record["issue"] for e in entries):
        return "frozen"
    if doi in published or any(e["doi"].casefold() == doi for e in entries):
        return "duplicate"
    if any(e["paper_id"] == p["id"] for e in entries):
        return "paper-id"
    # The Worker rate-limits anonymous submissions. Null is not a shared account.
    anonymous = record.get("anonymous") is True
    if anonymous:
        if record["github_id"] is not None or record["contributor"] != "anonymous":
            return "identity"
    else:
        if type(record["github_id"]) is not int or record["github_id"] <= 0:
            return "identity"
        day = now - timedelta(days=1)
        if sum(e["github_id"] == record["github_id"] and
               datetime.fromisoformat(e["accepted_at"]) > day for e in entries) >= 25:
            return "daily-limit"
    record["accepted_at"] = now.isoformat(timespec="seconds")
    path = "datasets/" + hashlib.sha256(doi.encode("ascii")).hexdigest() + ".json"
    entry = {k: record[k] for k in ("contributor", "github_id", "issue", "status", "accepted_at")}
    if anonymous:
        entry["anonymous"] = True
    entry.update(record["credit"])
    entry.update(doi=p["doi"], year=p["year"], title=p["title"], paper_id=p["id"],
                 topic=topic(p), papers=1, record=path, observations=len(p["observations"]),
                 thresholds=sum(len(s["thresholds"]) for s in p["series"]))
    entries.append(entry)
    return "accepted"


def git(*args):
    return subprocess.check_output(["git", *args], text=True, timeout=90).strip()


def base_dois():
    git("-C", "collection", "fetch", "--no-tags", "--depth=1", "origin", "gh-pages")
    page = git("-C", "collection", "show", "FETCH_HEAD:index.html")
    match = re.search(r"^const data=(.*);$", page, re.M)
    if not match:
        raise ValueError("Base site unavailable")
    return {p["doi"].casefold() for p in json.loads(match[1])["sources"]}


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=True, allow_nan=False, indent=2) + "\n")


def publish(record, original):
    # The checkout is the data-only community branch. A non-fast-forward
    # restarts from the latest index so concurrent issues cannot lose a paper.
    root = Path("collection")
    if record["issue"] != original["number"] or type(record["issue"]) is not int:
        raise ValueError("Incorrect issue")
    published = base_dois()
    for attempt in range(5):
        current = gh(f"repos/{REPO}/issues/{record['issue']}")
        if any(current[k] != original[k] for k in ("body", "title", "state")):
            return "superseded"
        git("-C", str(root), "fetch", "--depth=1", "origin", "community")
        git("-C", str(root), "switch", "--detach", "FETCH_HEAD")
        index = root / "community.json"
        feed = json.loads(index.read_text())
        status = add(record, feed["entries"], published, datetime.now(timezone.utc))
        if status != "accepted":
            return status
        target = root / feed["entries"][-1]["record"]
        target.parent.mkdir(exist_ok=True)
        if target.exists() or target.parent.is_symlink() or index.is_symlink():
            raise ValueError("Unexpected collection path")
        write_json(target, record)
        write_json(index, feed)
        git("-C", str(root), "add", "--", "community.json", str(target.relative_to(root)))
        git("-C", str(root), "-c", "user.name=github-actions[bot]",
            "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com",
            "commit", "-m", f"Add unreviewed submission #{record['issue']}")
        result = subprocess.run(["git", "-C", str(root), "push", "origin",
                                 "HEAD:refs/heads/community"], timeout=90)
        if result.returncode == 0:
            return status
        time.sleep(attempt + 1)
    raise RuntimeError("Could not push the collection update")


def run(stage):
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
    issue = event["issue"]
    if stage == "validate":
        try:
            status, record = screen(issue)
        except (ValueError, TypeError, KeyError, OverflowError, RecursionError):
            return "json"
        except subprocess.SubprocessError:
            return "transport"
        if record:
            write_json(Path("candidate.json"), record)
        return status
    if stage == "publish":
        return publish(json.loads(Path("incoming/candidate.json").read_text()), issue)
    raise ValueError("Invalid step")


if __name__ == "__main__":
    result = run(sys.argv[1])
    if not re.fullmatch("[a-z-]+", result):
        raise ValueError("Invalid result")
    with open(os.environ["GITHUB_OUTPUT"], "a") as output:
        print("status=" + result, file=output)
