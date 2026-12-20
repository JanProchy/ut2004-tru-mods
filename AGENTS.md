# Instructions for agents

## NetBench runs from a pinned checkout on the runner

The benchmark runner and the publisher on the runner VM (`t3-pve`) do not use main. They run from a pinned, detached
checkout of this repo (`~/netbench-releases/<id>/ut2004-tru-mods`), so a merge changes nothing until that checkout
is moved. This is on purpose: benchmark code must not change under a running job.

After merging anything under `tools/netbench/` or `docs/netbench-showcase.html`, on the runner:

1. `git -C ~/netbench-releases/<id>/ut2004-tru-mods fetch origin && git -C ... checkout --detach origin/main`
2. If `lineup.json`, a `suite-*.txt` or scenario files changed (even a label): in `tools/netbench` run
   `UT_ADMIN_URL=<admin url> python3 import-scenarios.py` and then `python3 -I suite.py sync`. Without this the
   coverage sync fails with HTTP 409 and ut-admin shows stale coverage.
3. Publish: `systemctl --user start ut-netbench-publish.service`, then read
   `journalctl --user -u ut-netbench-publish.service -n 20`. It must end with `publish: deployed <time>`.

Rules:

- **Do not leave a merge without step 1 to 3.** A page or suite change that is merged but not rolled out makes the
  site and ut-admin disagree, and the owner sees it as a bug.
- **A stopped publish is your problem to fix or report.** `deploy stopped`, `Publication blocked` and `netcode-guard`
  lines mean nothing was deployed and no new result reaches the site.
- **Dry-run page or suite changes on real data before merging**: in a scratch worktree on the runner,
  `bash publish.sh --stage <suite> <published copy> <new copy>` (copies are in `~/.local/state/ut-netbench/`), and
  compare the data blocks with the published copy. A change that drops data a netcode already shows is blocked by
  the deploy guard after the merge, not before.
- **The site itself (`ut2004-server`, `public-web/`) follows its main automatically.** Do not move that checkout by
  hand. See `AGENTS.md` in `ut2004-server`.
- **The bench host accepts one ssh command at a time.** Parallel ssh sessions lock the home address out. Go through
  the runner.
- **ut-admin and the web must show the same coverage.** Both count verified runs of the current lineup
  (`suite.py`: `verified_runs`, `published_index`). When you change one side, check the other.
