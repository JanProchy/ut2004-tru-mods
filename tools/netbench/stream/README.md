# NetBench Twitch stream

A spectator client on UTDV (CT 111) joins bench instance 1, films the shooter and the target with a director camera, and streams to Twitch. It is off by default. Start and stop it by hand with the systemd units below.

## Parts

- `TRUNetBenchStreamCam/`: a client-only package. `StreamConsole` (set as `Console=` in the stream client's ini) adds the `StreamCam` interaction on its first tick. StreamCam:
  - places six camera presets around the two players and checks line of sight to both (movers such as a lift block
    it, pawns do not);
  - frames them by the bisector with FOV = angle + 32° (at most 115°, both 200–2200 uu away);
  - cuts every 15 s, or after 2.5 s if a player is hidden, never before a shot has run 5 s;
  - frames a player the server stops sending (the lift target, hidden from the shooter) at its last known place for
    6 s, so the picture does not flip between the director and the spectator view;
  - with no director shot, films over the shooter's shoulder towards the target itself (the bench server's own
    spectator view differs by netcode: stock servers give an orbiting third-person camera);
  - reports what it draws (`shot=director<N>|shoulder|noshooter|card`) in the heartbeat;
  - draws the view with `Canvas.DrawPortal`.

  Build it on UTDV in `/mnt/data/stream/build`.
- `runner/feed.py` and `runner/netbench-stream-feed.service` (t3prox user unit): serve the current run, from the status feeds and the run logs, as overlay text over the LAN.
- `utdv/`, installed as root in `/mnt/data/stream` and `/etc/systemd/system`:
  - `utdv-stream-xvfb.service`: display :1 in a unit of its own, so a client restart never replaces the display that
    ffmpeg captures (a replaced display left ffmpeg sending the last frame, "Connection Lost", forever);
  - `client.sh`: writes `StreamCam.ini` (StreamServer = the bench address) and starts the UT2004 client on :1, with its
    own HOME and never display :0 or HOME=/home/ut;
  - `StreamConsole` keeps the client right by itself: reconnects every 30 s while not connected (the bench server
    restarts for every run), closes menus (connection lost, TAM login), hides the game HUD (the overlay says what runs),
    views the shooter in first person, and writes a
    heartbeat to `UT2004/UserLogs/StreamBeat.log` every 5 s (FileLog: on disk at once; the UT log is flushed in 4 KB
    blocks). StreamCam draws a "waiting for the next bench run" card while not connected;
  - `supervise.py`: restarts the client when it exits, its heartbeat stops for 45 s, it stays disconnected for 5 min, or
    it views someone else than the shooter for 90 s;
  - `stream.sh`: runs ffmpeg with x11grab plus the pulseaudio monitor, output fixed at 30 fps (`-r 30`; left to its
    estimate, ffmpeg started on an idle display chose a few fps and dropped most frames: a choppy stream), draws the
    overlay text. A watchdog restarts ffmpeg when frames stop for 30 s, the output stays under 20 fps for 30 s, or
    display :1 changes;
  - the units `utdv-stream-pulse`, `utdv-stream-xvfb`, `utdv-stream-client` and `utdv-stream` (it BindsTo the display).
    They are not enabled: `gate.py` (`utdv-stream-gate.service`, root, the only enabled unit) starts all four while the
    stream is on in ut-admin and stops all four while it is off, so a switched-off stream runs no game, display or
    ffmpeg. It keeps the last answer when the feed is down (`run/stream-enabled`) and, while off, reports
    `live=false` to the feed so ut-admin shows the stream as off.

## Control (ut-admin)

ut-admin, Netcode benchmark > Live > Twitch stream: stream on/off, bench (auto or 1-4), camera (director, shooter,
target). The settings live in ut-admin (`data/netbench-stream.json`). The runner feed posts its status to
`/api/runner/stream` every 5 s with the runner token and gets them back; it serves them to UTDV as `/control.json`,
with the bench resolved: in auto it follows a running bench instance, keeps it while it runs and for 45 s after its
server stops (the restart between runs), then moves to the lowest running one. The supervisor starts the client on
that bench's address, sends the camera key (F9/F10/F11, caught by StreamConsole) and posts the client's state and
ffmpeg's fps to the feed (`POST /utdv-status`), which passes them on to the panel. `stream.sh` sends nothing while the
stream is off. If the feed is unreachable it uses the last valid cached answer. Without one it stays off.

## Secrets

The Twitch stream key lives only in `/etc/utdv-stream/twitch.key` (root, mode 600), read by `stream.sh` at start. Never commit, print or log it.

## Start and stop

```bash
# runner
systemctl --user start netbench-stream-feed
# UTDV (as root in CT 111)
systemctl start utdv-stream-pulse utdv-stream-xvfb utdv-stream-client utdv-stream
systemctl stop utdv-stream utdv-stream-client utdv-stream-xvfb utdv-stream-pulse
```
