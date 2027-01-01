"""Validate public issue text as data. Never resolve URLs from submissions."""
import json
import math
import os
import sys
import subprocess
from paper_transport import assemble
from pathlib import Path

from coverage_check import coverage_error
from jsonschema import Draft202012Validator

SCHEMA = json.loads(Path(__file__).with_name("paper.schema.json").read_text())
UNITS = {"dynamic_viscosity": ["Pa.s", "P", "mPa.s"], "molar_cp": ["J/mol/K"],
         "specific_cp": ["J/kg/K"], "volumetric_cp": ["J/m3/K"],
         "ccr": ["C/min", "K/s"], "cwr": ["C/min", "K/s"]}


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate")
    return result


def number(raw):
    value = float(raw)
    if not math.isfinite(value):
        raise ValueError("number")
    return value


def validate(body):
    body = body.strip()
    if body.startswith("```json") and body.endswith("```"):
        body = body[7:-3].strip()
    item = json.loads(body, object_pairs_hook=unique, parse_float=number, parse_constant=number)
    if not isinstance(item, dict) or set(item) != {"paper", "credit"}:
        return "envelope"
    credit = item["credit"]
    if not isinstance(credit, dict) or set(credit) != {"agent", "family", "version"} or not all(
            isinstance(v, str) and v.isprintable() and v.strip() == v and 0 < len(v) <= 80
            for v in credit.values()):
        return "credit"
    paper = item["paper"]
    if not Draft202012Validator(SCHEMA).is_valid(paper):
        return "schema"
    rows = paper["observations"] + paper["series"]
    if not rows or len({r["id"] for r in rows}) != len(rows):
        return "ids"
    for obs in paper["observations"]:
        prop = obs["property"]
        if obs["unit"] not in UNITS[prop]:
            return "unit"
        if prop not in ("ccr", "cwr") and obs["temperature_K"] is None:
            return "temperature"
        if (obs["relation"] in ("<", ">")) != (obs["evidence"] == "bound"):
            return "bound"
    for series in paper["series"]:
        points = series["thresholds"]
        if len({p["rate_C_min"] for p in points}) != len(points):
            return "rates"
    return coverage_error(paper) or "ready"


if __name__ == "__main__":
    if len(sys.argv) > 1:
        body = Path(sys.argv[1]).read_text()
    else:
        try:
            body = assemble(json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())["issue"])
        except (ValueError, TypeError, KeyError, RecursionError, subprocess.SubprocessError):
            body = None
    try:
        status = validate(body) if body is not None else "parts"
    except (ValueError, RecursionError, OverflowError):
        status = "json"
    print(status)
    if os.getenv("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as out:
            print("status=" + status, file=out)
    elif status != "ready":
        sys.exit(1)
