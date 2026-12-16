# NetBench Twitch stream

A spectator client on UTDV (CT 111) joins bench instance 1, films the shooter and the target with a director camera, and streams to Twitch. It is off by default. Start and stop it by hand with the systemd units below.

## Parts

- `TRUNetBenchStreamCam/`: a client-only package. `StreamConsole` (set as `Console=` in the stream client's ini) adds the `StreamCam` interaction on its first tick. StreamCam:
  - places six camera presets around the two players and checks line of sight to both;
  - frames them by the bisector with FOV = angle + 32° (at most 115°, both 200–2200 uu away);
  - cuts every 15 s, or after 1 s if a player is hidden;
  - draws the view with `Canvas.DrawPortal`.

  Build it on UTDV in `/mnt/data/stream/build`.
- `runner/feed.py` and `runner/netbench-stream-feed.service` (t3prox user unit): serve the current run, from the status feeds and the run logs, as overlay text over the LAN.
- `utdv/`, installed as root in `/mnt/data/stream` and `/etc/systemd/system`:
  - `client.sh`: starts the UT2004 client on its own Xvfb display, with its own HOME and never display :0 or HOME=/home/ut;
  - `supervise.py`: follows the runner feed, reconnects when the run changes, closes menus;
  - `stream.sh`: runs ffmpeg with x11grab at 60 fps plus the pulseaudio monitor, with music off, and draws the overlay text;
  - the units `utdv-stream-pulse`, `utdv-stream-client` and `utdv-stream`.

## Secrets

The Twitch stream key lives only in `/etc/utdv-stream/twitch.key` (root, mode 600), read by `stream.sh` at start. Never commit, print or log it.

## Start and stop

```bash
# runner
systemctl --user start netbench-stream-feed
# UTDV (as root in CT 111)
systemctl start utdv-stream-pulse utdv-stream-client utdv-stream
systemctl stop utdv-stream utdv-stream-client utdv-stream-pulse
```
