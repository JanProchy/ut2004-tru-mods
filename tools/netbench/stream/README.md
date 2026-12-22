# NetBench Twitch stream

A spectator client on UTDV (CT 111) joins the selected bench instance, films the shooter and the target with a director camera, and streams to Twitch. It is off by default. Start and stop it by hand with the systemd units below.

## Parts

- `TRUNetBenchStreamCam/`: a client-only package. `StreamConsole` (set as `Console=` in the stream client's ini) adds the `StreamCam` interaction on its first tick. StreamCam:
  - places six camera presets around the two players and checks line of sight to both (movers such as a lift block
    it, pawns do not);
  - frames them by the bisector, locks the lens at the cut (at most 115°, both 200–2200 uu away), and follows larger movements with a critically damped pan;
  - cuts every 15 s, or after 2.5 s if a player is hidden, never before a shot has run 5 s;
  - frames a player the server stops sending (the lift target, hidden from the shooter) at its last known place for
    6 s, so the picture does not flip between the director and the spectator view;
  - with no director shot, films over the shooter's shoulder towards the target itself (the bench server's own
    spectator view differs by netcode: stock servers give an orbiting third-person camera);
  - reports what it draws (`shot=director<N>|shoulder|noshooter|card`) in the heartbeat;
  - draws the view with `Canvas.DrawPortal`.

  Build it on UTDV in `/mnt/data/stream/build`.
- `utdv/calm_textures.py`: the look of the bench maps on the stream. Their stock stone and brick change almost every pixel
  when the camera moves, too much for the encoder, so the stream client alone loads a copy of `ArenaTex.utx` that shows
  DM-Goliath's metal panels (same package GUID, so it still joins; maps and measuring clients are untouched). Generate it
  from a UT2004 install, copy it to `/mnt/data/stream/UT2004/StreamTextures/` and put
  `Paths=../StreamTextures/*.utx` before `Paths=../Textures/*.utx` in `Stream.ini` while the client is stopped.
- `runner/feed.py` and `runner/netbench-stream-feed.service` (t3prox user unit): serve the current run, schedule and filtered log events as a single JSON snapshot over the LAN.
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
    estimate, ffmpeg started on an idle display chose a few fps and dropped most frames: a choppy stream), composites the
    transparent graphics from `overlay.py` over the game. A watchdog restarts ffmpeg when frames stop for 30 s, the output stays under 20 fps for 30 s, or
    display :1 changes;
  - `music.sh` (`utdv-stream-music.service`, enabled): plays the game's soundtrack (`KR-*`, `SDG-ONS*`, shuffled,
    levelled to -24 LUFS) into the same PulseAudio sink. It starts and stops with `utdv-stream`. Loudness: `MUSIC_LUFS`
    in the unit; off: `systemctl disable --now utdv-stream-music`. Twitch may still mute a track it recognises;
  - the units `utdv-stream-pulse`, `utdv-stream-xvfb`, `utdv-stream-client` and `utdv-stream` (it BindsTo the display).
    They are not enabled: `gate.py` (`utdv-stream-gate.service`, root, the only enabled unit) starts all four while the
    stream is on in ut-admin and stops all four while it is off, so a switched-off stream runs no game, display or
    ffmpeg. It keeps the last answer when the feed is down (`run/stream-enabled`) and, while off, reports
    `live=false` to the feed so ut-admin shows the stream as off.

## Broadcast graphics

The renderer draws a transparent 1920×1080 plane four times per second. FFmpeg composites it over
the 30 fps game capture. The pipe repeats cached graphics at video rate so waiting for a new
overlay cannot stall X11 capture. The top strip shows the current test, network profile, run index and timer.
The timer uses the client's log creation time where available, otherwise the runner's start time
(which includes setup). The lower panels show five client events, four server events and the next three tests.
The server log counts confirmed UNREG, GHOST and HS LOST verdicts since the selected run started.
Switching benches or reconnecting rebuilds the totals from the journal using original event times.
The upper right lists the other three benches, with the current netcode, scenario, weapon and
run number for each active test. A bench without a public test is never shown with a previous result.
The two logs use **independent game clocks**. The client writes in batches, so rows need not line up.

A red six-second banner marks UNREG or GHOST. UNREG requires an explicit TRUNET rejection with
`bel=1`. A missing report (`new=0`) is labelled REFIRE. Other netcodes can show server hits and
end-of-run rates without live UNREG detection. REV is a corrected miss (Hit revoked) and raises no warning. In director mode the TRUnet v14
LG trail projects the replicated bolt endpoints into the camera for 240 ms. It uses no log timing or
hit prediction. Amber warnings also flag lost headshots or delayed
server data. After five seconds without a valid feed update the renderer clears the old run and
shows OFFLINE over the game. Between runs it shows the schedule and latest results.

The chart under the bench list shows the running test's metric for every netcode measured under the same
conditions: every field of `run.txt` that shapes a result must be equal (bench build, map, weapon, aim, links, tick, fps,
netspeed, moving shooter), only the random seeds and the run length may differ. Repeats are pooled with a 95 % range.
Each row shows the number of completed runs used for its value (n). Only the latest valid result per seed pair counts. A
reference set is compared with reference sets, a review with the sets of its own review directory. Only netcodes from
`lineup.json` that are not private in ut-admin appear. Without `private.txt` of the publisher there is no chart.

### Installation

1. On the runner, install `runner/broadcast.py` as `~/broadcast.py` and `runner/chart.py` as `~/chart.py` alongside
   `runner/feed.py` installed as `~/netbench-stream-feed.py` (Python 3.11+). Restart the user unit
   `netbench-stream-feed` and check `/overlay.json` on port 8790. Keep this service on the private LAN.
   The renderer reads only the filtered snapshot. Legacy text endpoints can contain raw logs. The runner needs access to
   the bench systemd journal over SSH via `sudo -n journalctl`. The server log file buffers events too long
   for live alerts.
2. On UTDV install `python3-pil` (tested with Pillow 11.1). Copy `utdv/overlay.py`, the complete
   `utdv/assets/` directory and executable `utdv/stream.sh` into `/mnt/data/stream/`, preserving the
   directory structure. Keep both machines' clocks synchronized. The renderer discards snapshots more than
   ten seconds away from its clock.
3. Check a local preview before switching on the stream in ut-admin. An already running encoder
   needs to restart to pick up a new renderer. The camera and stream gate need no changes.

### Offline checks

Run from this directory. The supplied snapshot contains only public display fields. With both
preview inputs set, the composite uses no display, network, GPU or Twitch key. Supply a 1080p still.

```bash
python3 -B -m unittest -v test_overlay
python3 -I utdv/overlay.py --snapshot examples/unreg.json --png /tmp/overlay.png
PREVIEW=/tmp/composite.png PREVIEW_BG=/path/to/spectator.png \
  PREVIEW_DATA=examples/unreg.json bash utdv/stream.sh
```

With a live feed and display, `PREVIEW=/tmp/live.png bash utdv/stream.sh` captures one frame and exits
before the stream control and key handling. Chakra Petch and JetBrains Mono ship with their OFL
licenses in `utdv/assets/`. The emblem comes from the TRU brand assets.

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
