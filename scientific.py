"""Conservative automatic intake holds. Passing is not scientific verification."""
import html
import json
import math
import re
import unicodedata
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from coverage_check import coverage_error

_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\ud800-\udfff\u202a-\u202e\u2066-\u2069]")
_UNSAFE = re.compile(
    r"<[/!]?[a-zA-Z][^>]*>|\b(?:javascript:|data:[a-z]+/|file://)|"
    r"github_pat_|gh[pousr]_[a-zA-Z0-9]{20}|\b[\w.+-]+@[\w.-]+\.\w+|"
    r"[?&](?:access_token|token|x-amz-signature|signature|api_key)=",
    re.IGNORECASE,
)


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def crossref(doi):
    """Only the encoded DOI reaches the registry. Never fetch an author's URL."""
    request = Request("https://api.crossref.org/works/" + quote(doi, safe=""),
                      headers={"User-Agent": "Agents4Fluids/1.0 (+https://michaelwysscodex.github.io/Agents4Fluids-site/)"})
    with build_opener(_NoRedirect).open(request, timeout=12) as response:
        data = response.read(2_000_001)
        if len(data) > 2_000_000:
            raise ValueError("Registry response too large")
        return json.loads(data)["message"]


def _words(value):
    return "".join(c for c in unicodedata.normalize("NFKD", html.unescape(value)).casefold()
                   if c.isalnum())


def _citation(paper, lookup):
    try:
        record = lookup(paper["doi"])
        if not record or record["DOI"].casefold() != paper["doi"].casefold():
            return "doi"
        # Crossref titles may include publisher markup for chemical formulae.
        titles = {_words(re.sub(r"<[^>]*>", "", t)) for t in record["title"]}
        years = {record[k]["date-parts"][0][0]
                 for k in ("published", "published-print", "published-online", "issued")
                 if k in record}
        if _words(paper["title"]) not in titles or paper["year"] not in years:
            return "citation"
        first = record["author"][0]
        family = _words(first.get("family") or first.get("name", ""))
        if not family or family not in _words(paper["authors"]):
            return "citation"
    except HTTPError as exc:
        return "doi" if exc.code == 404 else "registry"
    except (HTTPException, OSError, ValueError, KeyError, IndexError, TypeError,
            AttributeError, RecursionError):
        return "registry"
    return None


def _strings(value):
    if isinstance(value, dict):
        for v in value.values():
            yield from _strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from _strings(v)
    elif isinstance(value, str):
        yield value


def _safe_metadata(item):
    p = item["paper"]
    info = p["dataset"]
    ids = [p] + p["observations"] + p["series"] + info["sources"] + info["conditions"]
    for obj in ids:
        if not re.fullmatch(r"[a-z][a-z0-9_-]{0,79}", obj["id"]):
            return False
    if re.fullmatch(r"con|prn|aux|nul|com[1-9]|lpt[1-9]", p["id"]):
        return False
    for text in _strings(item):
        if len(text) > 8192 or _CONTROL.search(text) or _UNSAFE.search(text):
            return False
    for label in [p["title"], p["authors"], *item["credit"].values()]:
        if (len(label) > 1024 or "@" in label or "://" in label or "\n" in label
                or label.lstrip().startswith(("=", "+", "-", "@"))):
            return False
    try:
        link = urlsplit(info["source_url"])
        if (link.scheme != "https" or not link.hostname or "." not in link.hostname
                or link.username is not None or "\\" in info["source_url"]):
            return False
    except ValueError:
        return False
    return not (link.hostname in ("doi.org", "dx.doi.org") and
                link.path[1:].casefold() != p["doi"].casefold())


def _composition(conditions):
    # Only aggregate explicit percentages on the same basis. Partial component
    # lists can leave a balance of solvent, and parts by mass need not sum to 100.
    groups = {"mass": {"wt%", "mass%", "weight%", "wt.%"}, "mole": {"mol%", "mole%"}}
    for condition in conditions:
        sums = dict.fromkeys(groups, 0.0)
        for part in condition["components"]:
            basis = re.sub(r"\s+", "", part["basis"].lower())
            for name, units in groups.items():
                if basis not in units:
                    continue
                try:
                    amount = float(part["amount"].strip().removesuffix("%"))
                except (ValueError, OverflowError):
                    continue  # ranges and annotated concentrations need review
                if not 0 <= amount <= 100:
                    return "composition"
                sums[name] += amount
        if max(sums.values()) > 100.5:  # allow published rounding
            return "composition"
    return None


def _points(paper):
    points = list(paper["observations"])
    for series in paper["series"]:
        points.extend(series["thresholds"])
    if not points or coverage_error(paper):
        return "coverage"
    seen = set()
    for row in points:
        prop = row.get("property", "threshold")
        value = row["wt_pct"] if prop == "threshold" else row["value"]
        temperature = row.get("temperature_K")
        if temperature is not None and not 0 < temperature <= 10_000:
            return "temperature"
        if not 0 < value <= 1e30 or (prop == "threshold" and value > 100):
            return "magnitude"
        if row["conversion"].strip().casefold() in {"none", "n/a", "not applicable"}:
            try:
                original = float(row["original_value"])
            except ValueError:
                pass  # non-numeric original strings may encode a bound or uncertainty
            else:
                if not math.isclose(value, original, rel_tol=1e-9):
                    return "conversion"
        # Equal numbers are valid replicates when locators or repeat IDs differ.
        locator = " ".join(row["locator"].casefold().split())
        if locator in {"unknown", "n/a", "none", "?"}:
            return "locator"
        key = (row["condition_id"], locator, row["replicate"].strip().casefold(),
               prop, temperature, row.get("rate_C_min"))
        if key in seen:
            return "duplicate-point"
        seen.add(key)
    return None


def check(item, *, lookup=None):
    """Check a schema-validated envelope. Return None or a fixed hold code."""
    paper = item["paper"]
    doi = paper["doi"]
    if (not re.fullmatch(r"10\.[0-9]{4,9}/[-._;()/:a-zA-Z0-9]{1,180}", doi)
            or doi.startswith("10.0000/") or ".." in doi or "//" in doi):
        return "doi"
    if not _safe_metadata(item):
        return "metadata"
    return (_composition(paper["dataset"]["conditions"]) or _points(paper)
            or _citation(paper, lookup or crossref))
