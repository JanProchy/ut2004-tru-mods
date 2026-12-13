#!/usr/bin/env python3
"""Fail if lineup.json prose carries hardcoded percentages.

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


def main() -> int:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent / "lineup.json"
    try:
        netcodes = json.loads(path.read_text(encoding="utf-8"))["netcodes"]
        if not isinstance(netcodes, list) or not all(isinstance(n, dict) for n in netcodes):
            raise TypeError("netcodes must be a list of objects")
    except (OSError, ValueError, KeyError, TypeError) as e:
        print(f"{path}: cannot read netcodes: {e}", file=sys.stderr)
        return 2
    bad = 0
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
        print(f"{bad} hardcoded percentage(s): describe the mechanism, the numbers come from the data.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
