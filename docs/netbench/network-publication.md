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

The publisher intentionally stops the entire deployment when historical scoring inputs or lineup versions change. It retains the previous site, fails the service and logs an error under `ut-netbench-publish`. Inspect the service journal and compare the candidate against the new baseline before deciding whether to commission a new study or publish a separately labelled historical snapshot. Do not silently substitute the single-connection results.
