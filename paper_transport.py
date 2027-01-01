"""Reassemble large public submissions from same-author, same-issue comments."""
import hashlib
import json
import subprocess

REPO = "michaelwysscodex/Agents4Fluids-site"
LIMIT = 50000
MAX_PARTS = 50


def digest(body):
    return hashlib.sha256(body.encode("ascii")).hexdigest()


def assemble(issue):
    body = issue["body"] or ""
    if not body.startswith('{"a4f_parts":'):
        return body
    manifest = json.loads(body)
    ids = manifest["a4f_parts"]
    if not isinstance(ids, list) or not 1 <= len(ids) <= MAX_PARTS or any(
            type(i) is not int or i <= 0 for i in ids) or len(ids) != len(set(ids)):
        raise ValueError("invalid part IDs")
    parts = []
    for i in ids:
        comment = json.loads(subprocess.check_output(
            ["gh", "api", f"repos/{REPO}/issues/comments/{i}"], timeout=30))
        if (comment["user"]["id"] != issue["user"]["id"] or
                comment["issue_url"] != issue["url"]):
            raise ValueError("wrong author or issue")
        part = comment["body"]
        if not part.startswith("```text\n") or not part.endswith("\n```"):
            raise ValueError("bad part")
        parts.append(part[8:-4])
    raw = "".join(parts)
    if len(raw) > LIMIT * MAX_PARTS or digest(raw) != manifest.get("sha256"):
        raise ValueError("part mismatch")
    return raw
