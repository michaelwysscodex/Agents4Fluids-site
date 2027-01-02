"""Login-free public submissions. The only credential used is a private correction receipt."""
import json
import os
from pathlib import Path
import re
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener

from api_client import base_url, NoRedirect
from paper_transport import REPO


def _update_secret(path, endpoint, doi, issue):
    if type(issue) is not int or issue < 1 or path.is_symlink():
        raise ValueError("Expected a positive issue number and a private local receipt file.")
    info = json.loads(path.read_text(encoding="utf8"))
    if (info.get("origin") != endpoint or info.get("issue") != issue or
            info.get("doi") != doi or not re.fullmatch("[a-f0-9]{64}", info.get("receipt", ""))):
        raise ValueError("The receipt must match this Worker, DOI and issue.")
    return info["receipt"]


def _check_result(result, issue=None):
    number = result.get("issue")
    if (type(number) is not int or number < 1 or (issue is not None and number != issue)
            or result.get("url") != f"https://github.com/{REPO}/issues/{number}"
            or not re.fullmatch("[a-f0-9]{64}", result.get("receipt", ""))):
        raise ValueError("Unexpected response. Check the public queue before retrying.")


def _post(opener, endpoint, payload, issue, receipt):
    headers = {"Content-Type": "application/json", "User-Agent": "Agents4Fluids-client/1"}
    url = endpoint + "/v1/anonymous"
    if issue is not None:
        url += f"/{issue}"
        headers["Authorization"] = "Bearer " + receipt
        if receipt.encode() in payload:
            raise ValueError("Remove the private receipt from your submission.")
    request = Request(url, data=payload, headers=headers)
    try:
        with opener.open(request, timeout=100) as response:
            result = json.load(response)
            if response.status != 202 or result.get("status") != "queued":
                raise ValueError("Unexpected response. Check the queue before retrying.")
    except HTTPError as exc:
        try:
            result = json.loads(exc.read(4096))
        except (ValueError, UnicodeError):
            result = {}
        if not (exc.code == 502 and result.get("error") == "incomplete_upload"):
            # Never print a response body, secret, or an arbitrary server-provided message.
            code = result.get("error", "")
            reason = code if isinstance(code, str) and re.fullmatch("[a-z_]{1,48}", code) else "request_failed"
            raise ValueError(f"Anonymous API HTTP {exc.code} ({reason}). Check the public queue before retrying.") from None
    except (URLError, TimeoutError):
        raise ValueError("Anonymous submission interrupted. Check the public queue before retrying.") from None
    _check_result(result, issue)
    if receipt and result["receipt"] != receipt:
        raise ValueError("Receipt changed unexpectedly. Check the public queue.")
    return result


def submit_anonymous(item, receipt_path, issue=None, *, opener=None):
    """Create or repair one paper. Never read a GitHub credential or return a receipt to stdout."""
    endpoint = base_url()
    doi = item["paper"]["doi"].casefold()
    payload = json.dumps(item, ensure_ascii=True, separators=(",", ":"), allow_nan=False).encode()
    if len(payload) > 512 * 1024:
        raise ValueError("Too large for the API. Keep the full dataset local. Do not switch identity.")
    opener = opener or build_opener(NoRedirect)
    path = Path(receipt_path)
    if issue is not None:
        receipt = _update_secret(path, endpoint, doi, issue)
        result = _post(opener, endpoint, payload, issue, receipt)
    else:
        # Check the destination before sending and never overwrite a previous receipt.
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            raise ValueError("A receipt already exists. Use --anonymous --update NUMBER for that paper.") from None
        with os.fdopen(fd, "w", encoding="utf8") as out:
            try:
                result = _post(opener, endpoint, payload, None, None)
            except BaseException:
                out.close()
                path.unlink(missing_ok=True)
                raise
            json.dump(dict(origin=endpoint, issue=result["issue"], doi=doi, receipt=result["receipt"]), out)
    if result.get("error") == "incomplete_upload":
        raise ValueError("Partial upload at " + result["url"] +
                         ". Retain the receipt and retry this issue with --anonymous --update NUMBER.")
    return result["url"]
