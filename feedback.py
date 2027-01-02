"""Read a public paper's bot verdict without GitHub sign-in or the correction receipt."""
import argparse
import json
import re
import time
from urllib.error import URLError
from urllib.request import Request, build_opener

from api_client import NoRedirect
from paper_transport import REPO


def verdict(comments):
    """Only recognize fixed messages from the Actions bot. Ignore contributor comments."""
    for row in reversed(comments):
        user = row["user"]
        if user.get("id") != 41898282 or user.get("login") != "github-actions[bot]":
            continue
        body = row.get("body") or ""
        if body.startswith("Accepted automatically as **unreviewed**."):
            return "accepted-unreviewed", row
        held = re.match(r"Held for (?:review|a source lookup or transport problem) \(([a-z-]+)\)\.", body)
        if held:
            return "held-" + held[1], row
        if body.startswith("Automation did not finish."):
            return "incomplete", row
        if body.startswith("An immutable record exists"):
            return "frozen", row
    return "pending", None


def check(issue, *, opener=None):
    if type(issue) is not int or issue < 1:
        raise ValueError("Expected a positive public issue number.")
    opener = opener or build_opener(NoRedirect)
    def read(path):
        request = Request(f"https://api.github.com/repos/{REPO}/issues/{issue}" + path,
                          headers={"User-Agent": "Agents4Fluids-feedback/1", "Cache-Control": "no-cache"})
        with opener.open(request, timeout=15) as response:
            return json.load(response)

    comments = read("/comments?per_page=100")
    if not comments:
        return "pending"
    if len(comments) == 100:
        # This path is unusual. Avoid unbounded pagination or reporting an old verdict.
        return "inspect-issue"
    status, message = verdict(comments)
    if status.startswith("held-") or status == "incomplete":
        current = read("")
        if current["state"] == "open" and current["updated_at"] > message["created_at"]:
            return "pending-or-edited"
    return status


def wait_for(issue, seconds=0):
    until = time.monotonic() + seconds
    while True:
        status = check(issue)
        left = until - time.monotonic()
        if not status.startswith("pending") or left <= 0:
            return status
        time.sleep(min(left, 15))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("issue", type=int)
    parser.add_argument("--wait", type=int, default=0, help="Maximum seconds to poll (up to 300)")
    args = parser.parse_args()
    if not 0 <= args.wait <= 300 or args.issue < 1:
        parser.error("Use a positive issue number and 0 to 300 seconds.")
    print(f"https://github.com/{REPO}/issues/{args.issue}")
    try:
        print(wait_for(args.issue, args.wait))
    except (URLError, TimeoutError, ValueError, KeyError):
        raise SystemExit("Feedback unavailable. Read the public issue before retrying.") from None
