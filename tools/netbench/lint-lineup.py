#!/usr/bin/env python3
"""Fail if lineup.json prose carries hardcoded percentages, or a field is longer than ut-admin accepts.

lineup.json describes each netcode's mechanism; the numbers come from the measured data (netbench.json and the
page). A percentage typed into tag / desc / pros / cons goes stale with the next bench or netcode version, so this
check rejects any `<number>%` in those fields.

    python3 -I tools/netbench/lint-lineup.py [path/to/lineup.json]

Exit code 0 = clean, 1 = findings (one line per finding), 2 = file unreadable.
"""
import json
import re
import sys
from pathlib import Path

PCT = re.compile(r"\d+(\.\d+)?\s*%")
FIELDS = ("tag", "desc", "pros", "cons")
# ut-admin's SuiteNetcode limits (ut2004-server admin/web/backend/ut_admin/app.py): import-scenarios.py gets HTTP 422 past these
MAX_LEN = {"name": 60, "short": 30, "principle": 60, "color": 20, "author": 100, "version": 80, "source": 200, "tag": 300, "desc": 1000}
PATTERNS = {"key": r"^[A-Za-z0-9_.]{1,60}$", "package": r"^[A-Za-z0-9_.]{0,60}$", "mode": r"^(newnet|stock|game)$",
            "slug": r"^[a-z0-9][a-z0-9-]{0,18}$", "source": r"^(https://[^\s]*)?$", "since": r"^(\d{8}(-\d{0,6})?)?$"}


def main() -> int:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent / "lineup.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        netcodes, variants = data["netcodes"], data.get("variants", [])
        if not all(isinstance(x, list) and all(isinstance(n, dict) for n in x) for x in (netcodes, variants)):
            raise TypeError("netcodes and variants must be lists of objects")
        keys = {n.get("key") for n in netcodes if n.get("key")}
        for v in variants:   # suite.py studies: a variant counts towards an existing lineup netcode, or stands alone
            if "base" in v and v["base"] not in keys:
                raise ValueError(f"variant {v.get('key')!r}: base {v.get('base')!r} is not a lineup key")
        netcodes = netcodes + variants
        for field in ("key", "slug"):   # suite.py looks netcodes and variants up by key and names sets by slug
            vals = [n.get(field) for n in netcodes]
            dup = sorted({v for v in vals if v and vals.count(v) > 1})
            if dup:
                raise ValueError(f"duplicate {field} across netcodes and variants: {dup}")
    except (OSError, ValueError, KeyError, TypeError) as e:
        print(f"{path}: cannot read netcodes: {e}", file=sys.stderr)
        return 2
    bad = 0
    for n in netcodes:
        if "outdated" in n:   # one place decides: the switch in ut-admin, which reaches the page with the metadata
            print(f"{path}: {n.get('key', '?')}.outdated: set it in ut-admin (Netcode benchmark, Netcodes)")
            bad += 1
    for n in netcodes:
        for field, limit in MAX_LEN.items():
            val = n.get(field)
            if isinstance(val, str) and len(val) > limit:
                print(f"{path}: {n.get('key', '?')}.{field}: {len(val)} characters, ut-admin accepts at most {limit}")
                bad += 1
        for field, pat in PATTERNS.items():
            val = n.get(field, "")
            if not isinstance(val, str) or not re.fullmatch(pat, val):
                print(f"{path}: {n.get('key', '?')}.{field}: {val!r} does not match ut-admin's pattern {pat}")
                bad += 1
    for n in netcodes:
        for field in FIELDS:
            val = n.get(field)
            texts = val if isinstance(val, list) else [val] if isinstance(val, str) else []
            for i, text in enumerate(texts):
                if not isinstance(text, str):
                    print(f"{path}: {n.get('key', '?')}.{field}[{i}]: not a string: {text!r}", file=sys.stderr)
                    return 2
                for m in PCT.finditer(text):
                    where = f"{field}[{i}]" if isinstance(val, list) else field
                    print(f"{path}: {n.get('key', '?')}.{where}: hardcoded percentage {m.group(0)!r}: {text}")
                    bad += 1
    if bad:
        print(f"{bad} finding(s): describe the mechanism without numbers (they come from the data) and keep fields within ut-admin's limits.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
