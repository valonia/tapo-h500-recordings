# Tapo H500 Recordings

Copies the recordings stored on your Tapo H500 HomeBase to Home Assistant's media folder as mp4
files with thumbnails. Each clip is labelled with what the hub detected.

## Before you start

1. In the Tapo app, turn on **Me → Tapo Lab → Third-Party Compatibility**.
2. Give the H500 a fixed IP address in your router.

## Setup

1. Enter the hub's **IP address** and your **Tapo password**. The username is always `admin`, so it
   isn't asked for.
2. Start the add-on and open the **Log** tab. It lists the cameras on the hub, then every clip it saves:

   ```
   Logged in to H500 (1.3.20 …)
   Cameras on the hub: Garage (C410), Driveway (C510W)
   Saved Driveway 2026-12-13 18:38:07 (Motion, 21 s, downloaded in 3.5 s)
   ```

## Watching the clips

**Media → My media → tapo_h500** holds one folder per camera and day.

The add-on also keeps `sensor.camera_events` up to date:

- **State:** the number of events today.
- **Attribute `events`:** the 40 latest events, each with its camera, time, type and file.

For a dashboard list with inline playback, install the **camera-events-card** from the
[repository](https://github.com/valonia/tapo-h500-recordings#3-the-card).

## Good to know

- The H500 tolerates few logins. The add-on keeps one session open and waits 30 minutes after a
  refused login. If the hub stops answering, unplug it for 10 seconds. The recordings on it are safe.
- Recordings are only copied. Nothing is deleted or changed on the hub.
- An active 2K camera uses roughly a few GB per month at the default 30 days.
- Tested with an H500 on firmware 1.3.20. Please report other firmware versions on GitHub.
