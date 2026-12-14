#!/usr/bin/env python3
"""Adds the repo's scenario files to the scenario sets in ut-admin (Netcode benchmark → Scenario sets); names that
exist there already are left alone, so edits made in ut-admin win. <name>-1.txt … <name>-N.txt become one set with
N parts (part k runs on bench instance k). The "scenarios-" / "scen-" prefix is dropped, scenarios.txt = "default".
The run labels of every older version of the files (git history) go along, so ut-admin recognises sessions that ran
an older version. The standard suites (suite-<name>.txt + lineup.json) go along too and replace the ones stored there
(Netcode benchmark → Standard suite).

  python3 tools/netbench/import-scenarios.py [--dry-run]      (runner token as for runner.py)
"""
import re
import shlex
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from runner import call  # noqa: E402
import suite as S  # noqa: E402

HERE = Path(__file__).resolve().parent


def parse(path: Path, text: str | None = None) -> tuple[list[dict], list[str]]:
    rows, notes = [], []
    for line in (path.read_text() if text is None else text).splitlines():
        if not line.strip():
            continue
        if line.lstrip().startswith("#"):
            text = line.lstrip()[1:].strip()
            if not text.startswith("label "):   # the column header
                notes.append(text)
            continue
        f = shlex.split(line) + [""] * 12
        rows.append({"label": f[0], "mode": f[1], "aim": f[2], "netem": f[3], "seed": int(f[4] or 1), "package": f[5],
                     "move": int(f[6]) if f[6] else None, "target": f[7] or "bot", "tick": int(f[8] or 90), "weapon": f[9] or "lg",
                     "netem_in": f[10], "target_in": f[11]})
    return rows, notes


def main() -> None:
    groups: dict[str, dict[int, Path]] = {}
    for p in sorted(HERE.glob("scen*.txt")):
        m = re.fullmatch(r"(.+?)-(\d)", p.stem)
        base, k = (m.group(1), int(m.group(2))) if m else (p.stem, 1)
        name = re.sub(r"^(scenarios|scen)-", "", base) if base != "scenarios" else "default"
        groups.setdefault(name, {})[k] = p
    sets = []
    for name, files in sorted(groups.items()):
        parts, notes = [], []
        for k in sorted(files):
            rows, n = parse(files[k])
            parts.append(rows)
            if not notes:
                notes = n
        if name in ("lie-weapons", "v20-fleet", "120hz"):
            continue  # retain their label history below for archived sessions
        sets.append({"name": name, "notes": "\n".join(notes) + f"\n(imported from {', '.join(files[k].name for k in sorted(files))})",
                     "parts": parts})
    history = []
    for name, files in groups.items():
        for k, p in files.items():
            rel = p.relative_to(HERE.parent.parent)
            git = ["git", "-C", str(HERE.parent.parent)]
            for sha in subprocess.run(git + ["log", "--all", "--format=%H", "--", str(rel)], capture_output=True, text=True).stdout.split():
                text = subprocess.run(git + ["show", f"{sha}:{rel}"], capture_output=True, text=True).stdout
                labels = [r["label"] for r in parse(p, text)[0]]
                entry = {"name": name, "part": k, "parts": len(files), "labels": labels}
                if labels and entry not in history:
                    history.append(entry)
    lineup = S.load_lineup()
    # lie_min_bench: ut-admin applies the same bench-version rule to the trust rows as suite.py (LIE_MIN_BENCH)
    # each suite with the netcodes it runs on ("# netcodes:" header: lineup keys or lineup.json variants; default all)
    suites = [{**sd, "lineup": S.suite_lineup(sd, lineup), "lie_min_bench": S.LIE_MIN_BENCH}
              for sd in (S.load_suite(name) for name in S.suite_names())]
    for s in sets:
        print(f"{s['name']}: {len(s['parts'])} part(s), {sum(map(len, s['parts']))} runs")
    for s in suites:
        print(f"suite {s['name']}: {len(s['rows'])} runs of {s['secs']} s, {len(s['lineup'])} netcodes")
    if "--dry-run" not in sys.argv:
        print(f"{len(history)} older label sets from git")
        print("added:", call("/api/runner/scenarios", {"sets": sets, "history": history, "suites": suites}).get("added"))


if __name__ == "__main__":
    main()
