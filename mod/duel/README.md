# Duel (1v1) — Legacy Map-Vote Setup

> **Note:** Duel now runs on its own dedicated server instance (`ut2004-duel`, port `7877`), managed by [`server/duel/setup.sh`](../../server/duel/setup.sh). This script (`mod/duel/install.sh`) is kept for adding/removing a Duel map-vote entry on a shared TAM server.

```bash
sudo bash mod/duel/install.sh            # add Duel to TAM map vote (when empty, or --force)
sudo bash mod/duel/install.sh --test     # same on test instance
sudo bash mod/duel/install.sh --remove   # remove Duel from TAM map vote
```
