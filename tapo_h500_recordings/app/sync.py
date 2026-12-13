"""tapo-h500-recordings: copy a Tapo H500 HomeBase's recordings to a folder.

Logs in to the hub once and keeps that session (repeated logins wedge the
H500), looks for new clips every few minutes, downloads them one at a time,
remuxes them to mp4 with a thumbnail, and deletes days older than the
retention period. Optionally publishes the latest events to a Home Assistant
sensor so a dashboard card can list and play them.

The hub protocol code in h500lib/ is from Sujeom/tapo-h500-local-recordings
(MIT), see h500lib/LICENSE.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import shutil
import subprocess
import time
import unicodedata
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

from h500lib.api import H500Client, is_auth_failure
from h500lib.clips import detection_types, end_of, start_of


def apply_addon_options() -> None:
    """When running as a Home Assistant add-on, turn /data/options.json into settings."""
    options_file = Path("/data/options.json")
    if not (options_file.exists() and os.environ.get("SUPERVISOR_TOKEN")):
        return
    opts = json.loads(options_file.read_text())
    mapping = {
        "hub_host": "HUB_HOST", "password": "TAPO_PASSWORD", "language": "LANGUAGE",
        "poll_seconds": "POLL_SECONDS", "backfill_hours": "BACKFILL_HOURS",
        "retention_days": "RETENTION_DAYS", "log_level": "LOG_LEVEL",
    }
    for key, name in mapping.items():
        if opts.get(key) not in (None, ""):
            os.environ[name] = str(opts[key])
    if opts.get("cameras"):
        os.environ["CAMERAS"] = ",".join(opts["cameras"])
    folder = str(opts.get("folder") or "tapo_h500").strip("/")
    os.environ.setdefault("OUT_DIR", f"/media/{folder}")
    os.environ.setdefault("HA_MEDIA_PREFIX", f"media-source://media_source/local/{folder}")
    os.environ.setdefault("HA_URL", "http://supervisor/core")
    os.environ.setdefault("HA_TOKEN", os.environ["SUPERVISOR_TOKEN"])
    if opts.get("sensor"):
        os.environ["HA_SENSOR"] = str(opts["sensor"])


apply_addon_options()


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def read_env_file(path: str) -> dict[str, str]:
    out: dict[str, str] = {}
    if not path or not Path(path).exists():
        return out
    for line in Path(path).read_text().splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def secret(*names: str) -> str:
    """A secret from the environment, a *_FILE, or the optional CREDENTIALS_FILE (read each time)."""
    extra = read_env_file(env("CREDENTIALS_FILE"))
    for name in names:
        if env(name):
            return env(name)
        if env(name + "_FILE") and Path(env(name + "_FILE")).exists():
            return Path(env(name + "_FILE")).read_text().strip()
        if extra.get(name):
            return extra[name]
    return ""


HUB = env("HUB_HOST")
USERNAME = env("TAPO_USERNAME", "admin")
OUT = Path(env("OUT_DIR", "/recordings"))
LATEST = Path(env("LATEST_DIR", str(OUT / "_latest")))
POLL = int(env("POLL_SECONDS", "120"))
WINDOW_H = int(env("WINDOW_HOURS", "6"))
BACKFILL_H = int(env("BACKFILL_HOURS", "48"))
KEEP_DAYS = int(env("RETENTION_DAYS", "30"))
CAMERAS = {c.strip() for c in env("CAMERAS").split(",") if c.strip()}
LANG = env("LANGUAGE", "en")[:2]
HA_URL = env("HA_URL").rstrip("/")
HA_SENSOR = env("HA_SENSOR", "sensor.camera_events")
HA_MEDIA_PREFIX = env("HA_MEDIA_PREFIX").rstrip("/")
STATE = OUT / ".state.json"

# alarm_type codes reported by the hub (see h500lib/const.py for how they were identified).
LABELS = {
    "en": {2: "Motion", 6: "Person", 8: "Vehicle", 9: "Pet", 20: "Known face",
           22: "Unknown face", 17: "Doorbell", 19: "Tamper"},
    "sv": {2: "Rörelse", 6: "Person", 8: "Fordon", 9: "Djur", 20: "Känt ansikte",
           22: "Okänt ansikte", 17: "Ringklocka", 19: "Sabotage"},
}.get(LANG) or {}
PRIORITY = [17, 19, 20, 6, 8, 9, 22, 2]
SENSOR_NAME = {"sv": "Kamerahändelser idag"}.get(LANG, "Camera events today")

log = logging.getLogger("h500sync")


def slug(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9]+", "-", text).strip("-") or "camera"


def label_for(clip: dict) -> tuple[str, list[str]]:
    codes = detection_types(clip)
    names = [LABELS[c] for c in PRIORITY if c in codes and c in LABELS]
    return (names[0] if names else LABELS.get(2, "Motion")), names


def load_state() -> dict:
    try:
        return json.loads(STATE.read_text())
    except Exception:
        return {"done": {}, "events": []}


def save_state(state: dict) -> None:
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False))
    tmp.replace(STATE)


async def call(fn, *args, timeout: float = 90):
    """A blocking hub call in a thread, with a time limit: the hub sometimes never answers."""
    return await asyncio.wait_for(asyncio.to_thread(fn, *args), timeout)


def ffmpeg(*args: str) -> bool:
    r = subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *args], capture_output=True, text=True)
    if r.returncode:
        log.debug("ffmpeg: %s", r.stderr.strip()[:300])
    return r.returncode == 0


class Syncer:
    def __init__(self) -> None:
        self.client: H500Client | None = None
        self.state = load_state()
        self.last_login = 0.0
        self.first_poll = True
        self.published = False

    async def connect(self) -> None:
        wait = 60 - (time.time() - self.last_login)
        if wait > 0:  # never log in more than once a minute
            await asyncio.sleep(wait)
        password = secret("TAPO_PASSWORD", "TAPO_PASS")
        if not password:
            raise SystemExit("TAPO_PASSWORD is not set")
        self.last_login = time.time()
        client = H500Client(HUB, USERNAME, password, password)
        info = await call(client.connect)
        log.info("Logged in to %s (%s)", info.get("device_model"), info.get("sw_version"))
        self.client = client

    def disconnect(self) -> None:
        if self.client:
            try:
                self.client.close()
            except Exception:
                pass
        self.client = None

    async def download(self, cam: dict, clip: dict, folder: Path, base: str) -> bool:
        st, et = start_of(clip), end_of(clip)
        ts, mp4, jpg = (folder / (base + ext) for ext in (".ts", ".mp4", ".jpg"))
        size = 0
        with ts.open("wb") as f:
            async for chunk in self.client.iter_recording(cam, st, et):
                f.write(chunk)
                size += len(chunk)
        if size == 0:
            ts.unlink(missing_ok=True)
            return False
        ok = await asyncio.to_thread(ffmpeg, "-i", str(ts), "-c", "copy", "-movflags", "+faststart", str(mp4))
        if not ok:  # some clips carry a broken audio track: re-encode it, else drop it
            ok = await asyncio.to_thread(ffmpeg, "-err_detect", "ignore_err", "-i", str(ts), "-c:v", "copy",
                                         "-c:a", "aac", "-b:a", "64k", "-movflags", "+faststart", str(mp4))
        if not ok:
            ok = await asyncio.to_thread(ffmpeg, "-i", str(ts), "-c:v", "copy", "-an", "-movflags", "+faststart", str(mp4))
        ts.unlink(missing_ok=True)
        if not ok:
            mp4.unlink(missing_ok=True)
            return False
        await asyncio.to_thread(ffmpeg, "-ss", "1", "-i", str(mp4), "-frames:v", "1",
                                "-vf", "scale=640:-2", "-q:v", "4", str(jpg))
        return True

    async def poll(self) -> None:
        now = int(time.time())
        hours = BACKFILL_H if self.first_poll else WINDOW_H
        cams = await call(self.client.cameras)
        if self.first_poll:
            log.info("Cameras on the hub: %s", ", ".join(
                f"{c.get('alias')} ({c.get('device_model')})" for c in cams) or "none")
        new = 0
        for cam in cams:
            alias = cam.get("alias") or cam.get("device_model") or "Camera"
            if CAMERAS and alias not in CAMERAS:
                continue
            clips = await call(self.client.recent, cam, now - hours * 3600, now)
            if not clips:
                continue
            moments = [start_of(c) for c in clips if start_of(c)]
            dets = await call(self.client.detections, cam, min(moments) - 60, max(moments) + 60)
            by_time = {start_of(d): d for d in dets or [] if start_of(d)}
            for clip in sorted(clips, key=lambda c: start_of(c) or 0):
                st, et = start_of(clip), end_of(clip)
                if not st or not et or et > now - 10:
                    continue  # still recording
                key = f"{cam['device_id']}:{st}"
                if key in self.state["done"]:
                    continue
                for off in (0, -1, 1, -2, 2):
                    d = by_time.get(st + off)
                    if d:
                        clip = {**clip, **{k: d[k] for k in ("alarm_type", "events_1") if k in d}}
                        break
                label, labels = label_for(clip)
                local = datetime.fromtimestamp(st)
                folder = OUT / slug(alias) / local.strftime("%Y-%m-%d")
                folder.mkdir(parents=True, exist_ok=True)
                base = local.strftime("%H-%M-%S") + "_" + slug(label).lower()
                t0 = time.time()
                if not await asyncio.wait_for(self.download(cam, clip, folder, base), 600):
                    log.warning("Could not download %s %s", alias, local)
                    continue
                rel = f"{slug(alias)}/{local:%Y-%m-%d}/{base}"
                newest = max((e["start"] for e in self.state["events"] if e["camera"] == alias), default=0)
                self.state["done"][key] = rel
                self.state["events"].append({
                    "camera": alias, "start": st, "end": et, "time": local.strftime("%Y-%m-%d %H:%M:%S"),
                    "type": label, "types": labels, "file": rel + ".mp4", "image": rel + ".jpg",
                })
                if (folder / (base + ".jpg")).exists() and st >= newest:
                    LATEST.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(folder / (base + ".jpg"), LATEST / (slug(alias) + ".jpg"))
                new += 1
                log.info("Saved %s %s (%s, %d s, downloaded in %.1f s)", alias, local, label, et - st, time.time() - t0)
                save_state(self.state)
        self.first_poll = False
        if new or not self.published:
            self.publish()

    def cleanup(self) -> None:
        cutoff = (datetime.now() - timedelta(days=KEEP_DAYS)).strftime("%Y-%m-%d")
        for camdir in OUT.iterdir():
            if not camdir.is_dir():
                continue
            for day in camdir.iterdir():
                if day.is_dir() and re.fullmatch(r"\d{4}-\d{2}-\d{2}", day.name) and day.name < cutoff:
                    shutil.rmtree(day, ignore_errors=True)
                    log.info("Removed %s/%s", camdir.name, day.name)
        limit = time.time() - KEEP_DAYS * 86400
        self.state["events"] = [e for e in self.state["events"] if e["start"] >= limit]
        self.state["done"] = {k: v for k, v in self.state["done"].items()
                              if int(k.rsplit(":", 1)[1]) >= limit - 86400}
        save_state(self.state)

    def publish(self) -> None:
        """Publish the latest events as a Home Assistant sensor (optional)."""
        token = secret("HA_TOKEN")
        if not (HA_URL and token):
            return
        events = sorted(self.state["events"], key=lambda e: e["start"], reverse=True)
        today = datetime.now().strftime("%Y-%m-%d")
        latest = [{**e, "media": f"{HA_MEDIA_PREFIX}/{e['file']}"} if HA_MEDIA_PREFIX else e for e in events[:40]]
        body = {
            "state": sum(1 for e in events if e["time"].startswith(today)),
            "attributes": {
                "friendly_name": SENSOR_NAME, "icon": "mdi:cctv",
                "events": latest,
                "updated": datetime.now().isoformat(timespec="seconds"),
            },
        }
        req = urllib.request.Request(f"{HA_URL}/api/states/{HA_SENSOR}", data=json.dumps(body).encode(),
                                     headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
        try:
            urllib.request.urlopen(req, timeout=10).read()
            self.published = True
        except Exception as err:
            log.warning("Could not update Home Assistant: %s", err)

    async def run(self) -> None:
        if not HUB:
            raise SystemExit("HUB_HOST is not set")
        OUT.mkdir(parents=True, exist_ok=True)
        log.info("Hub %s, saving to %s, keeping %d days%s", HUB, OUT, KEEP_DAYS,
                 f", sensor {HA_SENSOR}" if HA_URL and secret("HA_TOKEN") else "")
        backoff = 0
        last_cleanup = 0.0
        last_publish = 0.0
        while True:
            try:
                if self.client is None:
                    await self.connect()
                await self.poll()
                backoff = 0
                if time.time() - last_cleanup > 3600:
                    self.cleanup()
                    last_cleanup = time.time()
                if time.time() - last_publish > 900:  # also refreshes "today" after midnight and HA restarts
                    self.publish()
                    last_publish = time.time()
                await asyncio.sleep(POLL)
            except Exception as err:
                self.disconnect()
                if is_auth_failure(err) or "Invalid authentication" in str(err):
                    log.error("The hub refused the login; waiting 30 minutes before trying again "
                              "(repeated logins can lock the hub)")
                    await asyncio.sleep(1800)
                    continue
                backoff = min(backoff * 2 or 60, 900)
                log.warning("Error (%s: %s); retrying in %d s", type(err).__name__, str(err)[:120], backoff)
                await asyncio.sleep(backoff)


if __name__ == "__main__":
    logging.basicConfig(level=env("LOG_LEVEL", "INFO").upper(), format="%(asctime)s %(levelname)s %(message)s")
    for noisy in ("pytapo", "h500lib"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    asyncio.run(Syncer().run())
