# Publishing the 15 December Network study

The [prelaunch protocol](network-cal7.md) and its reading rule are frozen at f5c941e. These notes describe the additional archive and publication checks. The archived copy uses Network hashes in place of the old timing hashes.

## Archive

Before starting the first connection, the operator saved the published HTML and public JSON in the private study directory. The JSON is pinned to the 09:48 UTC export. The live URL changes over time. Do not fetch a later export to reconstruct the baseline.

The following commands record how the files were created. They supplement the protocol and are not instructions to relaunch the study.

```bash
set -euo pipefail
cp "$HOME/.local/state/ut-netbench/netbench-showcase.html" "$root/baseline.html"
curl -fsSL https://therealunreal.net/netcode/netbench.json > "$root/baseline.json"
echo "50ee3759bf62b28b2dd25786cfb5ae5e5a9b497d3a6838e3bb8808483405e75b  $root/baseline.json" | sha256sum -c -
```

The collection unit records the start and end times. After the last successful wave it runs the following commands in the extracted scripts directory with exit-on-error enabled.

```bash
python3 -I network_study.py --audit "$root" > "$root/ledger.csv"
date -u -Is > "$root/validated"
```

The timestamp is a completion signal. Publication independently extracts the merged scripts from Git, compares the archived files and plan, replays all raw logs, requires byte-identical ledger output and compares the rebuilt HTML metrics, Network inputs, lineup and rankings with the pinned JSON. A partial archive cannot pass. Use the same Python environment as collection for replay.

## Preparation and deployment

From a separate tru-mods worktree containing the publication code and the merged plan commit, run the following against the **full archive**. Preserve stderr and check exit status. Never put a draft or failed extraction in the publisher checkout.

```bash
set -euo pipefail
cd tools/netbench
python3 -I network_publish.py --prepare "$root" > "$root/network-cal7.candidate.json"
python3 -I network_results.py "$root" > "$root/report.json"
```

Review all connections, paired comparisons, damage counts and source hashes. Include the candidate as `tools/netbench/network-cal7.json` only after successful validation. The site builder must include the private-package comparison filter from ut2004-server #24 before deployment. Build a staged page, run the Python tests and check the generated script against its matching export with `node test_presentation.cjs path/to/netcode.js path/to/netbench.json`. Check the public and admin variants separately.

## Live overlay since 16 December

`network-cal7.json` stays the validated record of this study. The publisher reads `network-study.json` instead: the cal7 rows of every lineup netcode plus TUS's own package from the paired [TUS original-package study](tus-original.md), which reused the cal7 network draws. Build it from the validated TUS results, which must name the pinned cal7 ledger and reproduce every cal7 row:

```bash
python3 -I tus_study.py --results "$tus_root" "$cal7_root" > "$tus_root/results.json"
python3 -I network_publish.py --combine "$tus_root/results.json" > network-study.json
```

Each publication overlays the stored connections, checks that they reproduce the stored Network points and resampling range, and recomputes the rankings' Network-only resampling (places, first share, paired differences) from the score components as they are published at that moment. New lag, weapons or trust runs therefore no longer stop publication.

The publisher still stops the entire deployment, keeps the previous site, fails the service and logs an error under `ut-netbench-publish` when a published netcode has no paired study, its lineup version differs from the one the study measured, or the Network scoring rules changed. Measure the new package or version on the cal7 workload before publishing it. Do not silently substitute the single-connection results.

### Changing the Network scoring

`network-study.json` stores the measured connections of every scored cell. Its points, finite-count ranges and bootstraps are derived from them under one scoring version, recorded as `net_spec_sha256` and `scoring_version`. After a change to `metrics.net` in `scoring.json` (and a version bump), run `python3 -I tools/netbench/network_publish.py --rescore` and commit the rewritten file with the spec. The connections and the study ledgers stay as measured. Replays of the frozen cal7 and TUS studies (`network_results.py`, `tus_study.py --results`) keep the Network scale those studies were computed with (`network_study.STUDY_NET_ZERO`, scoring 1.6.0), so they still reproduce their archived results byte for byte.

Scoring 1.7.0 (16 December) used this to re-anchor the Network zero points to Stock on the cal7 workload: inbound 55.84 and high ping 83.65, replacing the 13 December single-run references 41.99 and 67.51.
