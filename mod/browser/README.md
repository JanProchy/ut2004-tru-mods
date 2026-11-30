# TRUBrowser: List Server under Deathmatch

Server-only package (clients never download it) that reports configured gametypes (`TeamArenaMaster`, `ArenaMaster`, `iTeamArenaMaster`) as `xDeathMatch` in master server queries and UDP status replies so players without TAM pre-installed can find the server in the Deathmatch tab.

| Class | Role |
|---|---|
| `TRUBrowser` | `ServerActor` that registers `TRUBrowserMut`. Configured via `[TRUBrowser_vN.TRUBrowser]` (`ReportAs=xDeathMatch`, `ForGames=...`) |
| `TRUBrowserMut` | Overrides `GetServerDetails` to rewrite the reported `GameType` while storing the real mode in server rules (`GameType=TeamArenaMaster`), hidden from the mutator list |

`ut-agent` reads the real mode from the `GameType` rule and exposes the browser value as `listed_as`.

```bash
sudo bash mod/browser/build.sh TRUBrowser_v2
sudo bash mod/browser/install.sh TRUBrowser_v2   # when empty (or --force)
sudo bash mod/browser/install.sh --remove        # revert to reporting TeamArenaMaster
```
