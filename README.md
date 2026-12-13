# Tapo H500 Recordings for Home Assistant

> [!NOTE]
> **Looking for the full-featured option?** [Sujeom/tapo-h500-local-recordings](https://github.com/Sujeom/tapo-h500-local-recordings)
> is a complete H500 integration, with a calendar, face naming, notifications, hub controls and
> eight dashboard cards. This add-on builds on its protocol work.
>
> This add-on is a small alternative for one situation. That integration currently pins an older
> `pytapo` than [Tapo: Cameras Control](https://github.com/JurajNyiri/HomeAssistant-Tapo-Control),
> so the two can't run in the same Home Assistant
> ([issue #6](https://github.com/Sujeom/tapo-h500-local-recordings/issues/6)). This add-on runs in its
> own container, so it works alongside Tapo: Cameras Control. If you don't use Tapo: Cameras Control,
> the integration above is probably the better choice.

A Home Assistant add-on that copies the recordings stored on a **Tapo H500 HomeBase** into Home
Assistant's media folder as mp4 files with thumbnails, entirely over your LAN. Each clip is labelled
with what the hub detected. A dashboard card lists the latest events and plays them inline.

The H500 keeps its cameras' recordings on its own disk, and normally the only way to watch them is the
Tapo app. Integrations such as Tapo: Cameras Control ask the *camera* for recordings, and a camera that
records to the hub answers that it has no storage. This add-on asks the *hub* instead.

## What you get

- **Every clip** under **Media → My media → tapo_h500**, in one folder per camera and day. Each clip is
  an mp4 with a thumbnail, labelled with what the hub detected: motion, person, vehicle, pet, known or
  unknown face, doorbell or tamper.
- **A sensor**, `sensor.camera_events`:
  - **State:** the number of events today.
  - **Attribute `events`:** the 40 latest events, each with its camera, time, type and clip.

  Use it in automations, for example "notify me if a person is seen at the driveway at night".
- **A dashboard card** that lists the latest events with thumbnails. Click an event to play the clip
  right in the card.

## Requirements

- Home Assistant OS or Supervised, since add-ons need the add-on store.
- A Tapo H500 HomeBase, with the cameras recording to its disk.
- The password of your Tapo account. The hub's local username is always `admin`.
- **Third-Party Compatibility** turned on in the Tapo app (Me → Tapo Lab → Third-Party Compatibility).
- A fixed IP address for the H500 (set it in your router).

**Tested with:** an H500 on firmware 1.3.20 with C510W, C410 and C120 cameras. Other firmware versions
may behave differently. Please open an issue if yours does.

## Install

[![Add repository to Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fvalonia%2Ftapo-h500-recordings)

1. Click the button above. You can also go to **Settings → Add-ons → Add-on Store → ⋮ → Repositories**
   and add `https://github.com/valonia/tapo-h500-recordings`.
2. Install **Tapo H500 Recordings**.
3. On the **Configuration** tab, enter the hub's IP address and your Tapo password.
4. Start the add-on and open the **Log** tab:

   ```
   Logged in to H500 (1.3.20 Build 20260605 rel.62028)
   Cameras on the hub: Garage (C410), Driveway (C510W)
   Saved Driveway 2026-12-13 18:38:07 (Motion, 21 s, downloaded in 3.5 s)
   ```

   The first start fetches the last 48 hours. After that it is quiet until a new clip arrives.

## Settings

| Setting | Default | |
| --- | --- | --- |
| H500 IP address | – | The hub's IP address. |
| Tapo password | – | Your Tapo account password. |
| Language | `en` | `en` or `sv`, for event labels and the sensor name. |
| Folder | `tapo_h500` | Folder under `/media` for the recordings. |
| Sensor | `sensor.camera_events` | The sensor that receives the latest events. |
| Cameras | all | Only these cameras, by their names in the Tapo app. |
| Check interval | `120` s | How often to look for new clips. |
| First fetch | `48` h | How far back to fetch the first time the add-on starts. |
| Keep days | `30` | Recordings older than this are deleted from the folder, never from the hub. |

## The dashboard card

1. Copy [`card/camera-events-card.js`](card/camera-events-card.js) to your `config/www/` folder.
2. Go to **Settings → Dashboards → ⋮ → Resources** and add the URL `/local/camera-events-card.js` as a
   JavaScript module.
3. Add the card to a dashboard:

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

- **How it works:** the add-on logs in to the hub once and keeps the session open, because repeated
  logins can lock up the H500. It looks for new clips every couple of minutes and downloads them one
  at a time from the hub's media port (8800). The video is copied without re-encoding.
- **If the hub stops answering:** the add-on waits 30 minutes after a refused login. If the hub still
  doesn't answer, unplug it for 10 seconds. Its recordings are not affected.
- **Nothing changes on the hub.** Recordings are only copied.
- **Broken audio:** some clips carry a damaged audio track. The add-on then re-encodes the audio, or
  saves the clip without sound if that fails too.
- **Disk space:** about 150 KB per second of 2K video, so an active camera can use a few GB per month.

## Credits

The hub protocol code in
[`tapo_h500_recordings/app/h500lib/`](tapo_h500_recordings/app/h500lib) comes from
[Sujeom/tapo-h500-local-recordings](https://github.com/Sujeom/tapo-h500-local-recordings) (MIT).
That project reverse engineered the H500's search and download protocol and documented it in detail.
It is a full Home Assistant integration. This add-on is a small separate service built on the same
protocol, and it runs alongside Tapo: Cameras Control without a library version conflict.

Not affiliated with TP-Link.

## License

MIT, see [LICENSE](LICENSE). The `h500lib` folder keeps its own MIT license:
[h500lib/LICENSE](tapo_h500_recordings/app/h500lib/LICENSE).
