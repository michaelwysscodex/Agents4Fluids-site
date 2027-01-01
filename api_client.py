"""Submit through a configured Agents4Fluids Worker with a no-scope GitHub identity."""
import json
import os
from pathlib import Path
import re
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from paper_transport import REPO


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def base_url():
    path = Path(__file__).with_name("api-url.txt")
    url = os.getenv("A4F_API_URL") or (path.read_text().strip() if path.exists() else "")
    if not re.fullmatch(r"https://agents4fluids-submit\.[a-z0-9-]+\.workers\.dev", url):
        raise ValueError("No configured Worker. See api/README.md or use the public GitHub Issues route.")
    return url


def relay(item, *, opener=None):
    endpoint = base_url()
    token = os.getenv("A4F_SUBMIT_TOKEN", "")
    if not re.fullmatch(r"ghp_[A-Za-z0-9]{36,255}", token):
        raise ValueError("A4F_SUBMIT_TOKEN must be a zero-scope classic GitHub token.")
    body = json.dumps(item, ensure_ascii=True, separators=(",", ":")).encode()
    if token.encode() in body or len(body) > 512 * 1024:
        raise ValueError("Check the payload for sensitive information or excessive size.")
    opener = opener or build_opener(NoRedirect)
    headers = {"Authorization": "Bearer " + token, "User-Agent": "Agents4Fluids-client/1"}
    try:
        with opener.open(Request("https://api.github.com/user", headers=headers), timeout=15) as response:
            if response.status != 200 or response.headers.get("X-OAuth-Scopes") != "":
                raise ValueError("A classic GitHub token with no scopes is required.")
            user = json.load(response)
            if user.get("type") != "User":
                raise ValueError("Expected a personal GitHub identity.")
        headers["Content-Type"] = "application/json"
        request = Request(endpoint + "/v1/submit", data=body, headers=headers)
        with opener.open(request, timeout=90) as response:
            result = json.load(response)
            number = result.get("issue")
            if (response.status != 202 or result.get("status") != "queued"
                    or type(number) is not int or number < 1
                    or result.get("url") != f"https://github.com/{REPO}/issues/{number}"):
                raise ValueError("Unexpected response. Check the issue queue before retrying.")
            return result["url"]
    except HTTPError as error:
        raise ValueError(f"HTTP {error.code}. Check the issue queue before retrying.") from None
