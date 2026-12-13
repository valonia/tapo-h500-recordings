# tapo-h500-recordings

Copies the recordings stored on a **Tapo H500 HomeBase** to a normal folder, as mp4 files with
thumbnails, entirely over your LAN. It runs as a Home Assistant add-on, in Docker, or as a plain Python script, and it includes an
optional Home Assistant sensor and a dashboard card that lists the latest events and plays them inline.

The H500 keeps its cameras' recordings on its own disk, and normally the only way to watch them is the
Tapo app. Home Assistant integrations such as Tapo: Cameras Control ask the *camera* for recordings,
and a camera that records to the hub answers that it has no storage. This service asks the *hub*
instead.

```
recordings/
├── Driveway/
│   └── 2026-12-13/
│       ├── 18-20-57_vehicle.mp4
│       ├── 18-20-57_vehicle.jpg
│       ├── 18-38-07_motion.mp4
│       └── 18-38-07_motion.jpg
├── Garage/ …
└── _latest/            # newest thumbnail per camera
    ├── Driveway.jpg
    └── Garage.jpg
```

## How it works

- It logs in to the hub **once** and keeps that session open, because repeated logins can lock up the H500.
- Every couple of minutes it asks the hub for new clips from each camera.
- It downloads each finished clip from the hub's media port (8800), remuxes it to mp4 without
  re-encoding the video, and saves a thumbnail next to it.
- Every clip is labelled with what the hub detected: motion, person, vehicle, pet, known or unknown
  face, doorbell or tamper. Labels are available in English or Swedish.
- Days older than `RETENTION_DAYS` are deleted from the folder. Nothing is ever deleted or changed on the hub.

## Requirements

- A Tapo H500 HomeBase, with the cameras recording to its disk.
- The password of your Tapo account. The hub's local username is `admin`.
- **Third-Party Compatibility** turned on in the Tapo app (Me → Tapo Lab → Third-Party Compatibility).
- A fixed IP address for the H500 (set it in your router).

**Tested with:** an H500 on firmware 1.3.20 with C510W, C410 and C120 cameras, and TD21 doorbells (by
the upstream project). Other firmware versions may behave differently. Please open an issue if yours
does.

There are three ways to run it. Pick one.

## Option 1: Home Assistant add-on (Home Assistant OS / Supervised)

[![Add repository to Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fvalonia%2Ftapo-h500-recordings)

1. Click the button above. You can also go to **Settings → Add-ons → Add-on Store → ⋮ → Repositories**
   and add `https://github.com/valonia/tapo-h500-recordings`.
2. Install **Tapo H500 Recordings**.
3. Under **Configuration**, enter the hub's IP address and your Tapo password.
4. Start the add-on and watch the **Log** tab.

The clips appear under **Media → My media → tapo_h500**, and `sensor.camera_events` is updated
automatically. You don't need a token. Add the card as described in [The card](#3-the-card).

## Option 2: Docker

```bash
git clone https://github.com/valonia/tapo-h500-recordings.git
cd tapo-h500-recordings
cp .env.example .env      # set HUB_HOST and TAPO_PASSWORD
docker compose up -d --build
docker compose logs -f
```

If you would rather not keep the password in `.env`, `TAPO_PASSWORD_FILE` can point to a file that
contains only the password. A Docker secret works for this.

## Option 3: Without Docker

It is a plain Python script that needs Python 3.11 or newer, ffmpeg, and `pytapo` version 3.4.18.

```bash
git clone https://github.com/valonia/tapo-h500-recordings.git
cd tapo-h500-recordings/tapo_h500_recordings/app
python3 -m venv .venv
.venv/bin/pip install pytapo==3.4.18
sudo apt install ffmpeg        # or: brew install ffmpeg / winget install ffmpeg
HUB_HOST=192.168.1.50 TAPO_PASSWORD='…' OUT_DIR=$HOME/recordings TZ=Europe/Stockholm \
  .venv/bin/python sync.py
```

On Windows the venv paths are `.venv\Scripts\pip` and `.venv\Scripts\python`. Set the variables
with `set` (cmd) or `$env:NAME = "value"` (PowerShell).

To start it automatically on Linux, create a systemd service, for example
`/etc/systemd/system/tapo-h500-recordings.service`:

```ini
[Unit]
Description=Tapo H500 recordings sync
After=network-online.target
Wants=network-online.target

[Service]
WorkingDirectory=/opt/tapo-h500-recordings/tapo_h500_recordings/app
EnvironmentFile=/opt/tapo-h500-recordings/.env
ExecStart=/opt/tapo-h500-recordings/tapo_h500_recordings/app/.venv/bin/python -u sync.py
Restart=always
RestartSec=30

[Install]
WantedBy=multi-user.target
```

Then run `sudo systemctl enable --now tapo-h500-recordings` and follow the log with
`journalctl -u tapo-h500-recordings -f`. In the `.env` file, set `OUT_DIR` to a real folder, such as
`/srv/recordings`.

## What the log looks like

The first lines list the cameras the hub knows about, followed by every clip it saves:

```
INFO Logged in to H500 (1.3.20 Build 20260605 rel.62028)
INFO Cameras on the hub: Garage (C410), Driveway (C510W)
INFO Saved Driveway 2026-12-13 18:38:07 (Motion, 21 s, downloaded in 3.5 s)
```

Once it has caught up it is quiet until a new clip arrives.

## Settings (Docker and stand-alone)

The add-on has the same settings on its **Configuration** tab.

| Variable | Default | |
| --- | --- | --- |
| `HUB_HOST` | – | IP address of the H500. Give it a fixed address in your router. |
| `TAPO_PASSWORD` | – | Your Tapo account password. |
| `TAPO_USERNAME` | `admin` | Leave as is. The hub refuses the cloud e-mail address. |
| `POLL_SECONDS` | `120` | How often to look for new clips. |
| `WINDOW_HOURS` | `6` | How far back each check looks. |
| `BACKFILL_HOURS` | `48` | How far back the first run looks. |
| `RETENTION_DAYS` | `30` | Days older than this are deleted from the folder. |
| `CAMERAS` | all | Comma-separated camera names, as in the Tapo app. |
| `LANGUAGE` | `en` | `en` or `sv`, for labels and the sensor name. |
| `TZ` | UTC | Time zone used for folder and file names. |
| `OUT_DIR` | `/recordings` | Folder inside the container. |
| `LATEST_DIR` | `$OUT_DIR/_latest` | Newest thumbnail per camera. |

## Home Assistant with Docker or stand-alone (optional)

The add-on does steps 1 and 2 for you. Only the card (step 3) is needed.

### 1. Let Home Assistant see the folder

Mount the recordings folder into the Home Assistant container, for example as `/media/cameras`.
Every clip can then be browsed and played under **Media → My media → cameras**.

### 2. The sensor

Set `HA_URL`, `HA_TOKEN` (a long-lived access token) and
`HA_MEDIA_PREFIX=media-source://media_source/local/cameras`.

The service then keeps a sensor up to date:

- **Entity:** `sensor.camera_events`, or whatever `HA_SENSOR` is set to.
- **State:** the number of events today.
- **Attribute `events`:** the 40 latest events.

Use the state in automations, for example "notify me when a person is seen at the driveway at night".

The sensor is set through the REST API, so it disappears when Home Assistant restarts. The service
recreates it within 15 minutes.

### 3. The card

Copy `card/camera-events-card.js` to `config/www/` and add it as a dashboard resource:
**Settings → Dashboards → ⋮ → Resources**, URL `/local/camera-events-card.js`, type JavaScript module.

Then add the card to a dashboard:

```yaml
type: custom:camera-events-card
entity: sensor.camera_events   # default
camera: Driveway               # optional: only this camera
count: 8                       # default 8
title: Latest events           # optional
```

Each row shows a thumbnail, the time, the camera, what was detected and the clip length. Click a row to
play the clip inside the card. The video is fetched through Home Assistant with a signed,
time-limited URL, so the card also works remotely. The card follows Home Assistant's language
(English or Swedish).

## Good to know

- **Lock-ups:** the H500 tolerates few logins. The service waits at least one minute between logins
  and 30 minutes after a refused login. If the hub still stops answering, restart it (unplug it for
  10 seconds). Its recordings are not affected.
- **One media session at a time:** the hub serves one download at a time, so clips are fetched one
  after another.
- **Broken audio:** some clips carry a damaged audio track. The service re-encodes the audio, or saves
  the clip without sound when that fails too. The video is never re-encoded.
- **Disk space:** about 150 KB per second of 2K video, so an active camera can use a few GB per month.

## Credits

The hub protocol code in [`h500lib/`](tapo_h500_recordings/app/h500lib) comes from
[Sujeom/tapo-h500-local-recordings](https://github.com/Sujeom/tapo-h500-local-recordings) (MIT).
That project reverse engineered the H500's search and download protocol and documented it in detail.
It is a full Home Assistant integration. This repository is a small stand-alone service built on the
same protocol, and it runs alongside Tapo: Cameras Control without a library version conflict.

Not affiliated with TP-Link.

## License

MIT, see [LICENSE](LICENSE). `h500lib/` keeps its own MIT license: [h500lib/LICENSE](tapo_h500_recordings/app/h500lib/LICENSE).
