# Setup guide

This walks you from a cloud-dependent **Golmar ART4HW / G2Call+** to a fully
local one, with a doorbell push + snapshot, **live video** and **door-open** in
Home Assistant — no cloud, no vendor code.

> Read [LEGAL.md](LEGAL.md) first. Use only with your own hardware.

## Overview — two parts, installed in this order

This project has **two** components. You need both:

1. **Add-on — _Golmar Local Cloud_** (the engine): emulates the Golmar/Quvii
   cloud. The door station talks to *it* instead of the internet. Install and
   **start** this **first**.
2. **Integration — _Golmar Local_** (the Home Assistant side): creates the
   entities (doorbell event, snapshot, …) by reading the add-on's control API on
   port `8099`. Install this **second** — when you add it, it asks for that
   control API (Host = your Home Assistant host IP, Port = `8099`).

The full flow is: **install add-on → DNS rewrites → (optional) set
`device_password` for door + video → start it → bootstrap (power-cycle the door
station once) → it goes offline → install the integration → test a call.** Each
step is below.

> **What you'll end up with** (all local): a doorbell **event**, a caller
> **snapshot** image, a live **camera**, an **Open door** button, and diagnostic
> sensors. The camera and door button need `device_password` (step in §6/§7).

> **A one-time door-station reboot is required.** During bootstrap the add-on can
> only capture your device's discovery blob and IoT shadow while the monitor
> *re-provisions*, which happens when it **boots**. Plan to be able to
> **power-cycle the door station** once (see step 3).

## 0. What you need

- Home Assistant OS / Supervised (so you can install add-ons).
- A way to create **DNS rewrites** on your network: the AdGuard Home add-on,
  Pi-hole, or your router's local-DNS feature.
- The monitor's IP (fixed/reserved via DHCP is strongly recommended).
- One-time internet access from the Home Assistant host **during bootstrap**
  (to capture your device's discovery blob and IoT shadow). After that it runs
  with no internet at all.
- **For door + live video (optional):** your monitor's **bind code** — the
  ~8-character code on the device's QR label, also shown in the Quvii / G2Call+
  app under the device's details (not your account password). You'll put it in the
  add-on's `device_password` option.
- **For live video only:** nothing extra to install — `ffmpeg` and the crypto
  library ship inside the add-on image.

## 1. Install the add-on

One click (adds the add-on repository):

[![Open your Home Assistant instance and add this add-on repository.](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fhugorobloximinec%2Fha-golmar-local)

…or manually: Settings → Add-ons → Add-on Store → ⋮ (top right) → **Repositories**
→ paste this repository's URL → **Add**. Then install **Golmar Local Cloud**. Do
**not** start it yet.

> **Port 443.** The add-on uses host networking and must bind **443** (the
> monitor's discovery is HTTPS on the fixed vendor hostname, port 443). If
> another add-on already uses 443 (e.g. an NGINX/SSL proxy) you must free it or
> run this on a host where 443 is available. MQTT and the snapshot upload use
> ports the emulator controls, so only 443 is a hard requirement. **If you can't
> free 443**, run the emulator on a dedicated LAN IP with the standalone
> deployment instead — see [`standalone/`](../standalone/README.md).

## 2. DNS rewrites

Point the vendor hostnames at your **Home Assistant host IP** (the IP where the
add-on listens, because of host networking). The two the *monitor* uses:

| Hostname | Rewrite to |
|---|---|
| `golmar.qvcloud.net` | Home Assistant host IP |
| `mqttsr1.qvcloud.net` | Home Assistant host IP |
| your object-store host (see note) | Home Assistant host IP |

In **AdGuard Home**: Filters → DNS rewrites → add each hostname → your HA IP.
Make sure the monitor actually uses this DNS server (it should, if it gets DNS
from your router/DHCP pointing at AdGuard/Pi-hole).

> **Needed for the caller snapshot.** On a call the monitor uploads the photo
> over HTTPS to its cloud **object store**, *not* to `golmar.qvcloud.net`. That
> host is device-specific: it's the `serverHost` in your captured shadow, e.g.
> `<bucket>.s3.<region>.amazonaws.com` (AWS S3, EU devices) or a `*.aliyuncs.com`
> host (Aliyun OSS, CN devices). Add a rewrite for **that** host too or the photo
> never reaches the add-on's fake-S3. The call event and live video still work
> without it — only the snapshot is affected. The built-in DNS below handles this
> for you, which is the easy way to not get it wrong.

> You do **not** need to redirect the app/login hostnames (`r1-*-sec`,
> `oauth2r*`, `tdkopenapir*`, …). The *monitor* only uses the two above.

> **No AdGuard/Pi-hole? (recommended, and simplest)** Enable the add-on's
> **built-in DNS** instead: set `dns_server: true`. The add-on then answers the
> vendor hostnames **and the cloud object store** (AWS S3 / Aliyun OSS, for the
> snapshot) → itself, and forwards everything else. Point your router's (or just
> the monitor's) DNS at the Home Assistant host, and skip the manual rewrites
> above — including the device-specific object-store host. (Needs port 53.)

## 3. Bootstrap (one time): capture your device's data

The emulator ships empty. Bootstrap captures *your* device's discovery blob and
IoT shadow by proxying to the real cloud once.

1. Leave `mode: bootstrap` (the default) and `auto_offline: true`. The default
   `upstream_dns: 1.1.1.1` lets the add-on reach the real cloud even though your
   DNS now points the vendor hostnames at the add-on.
2. **Start** the add-on and open its **Log**.
3. **Power-cycle the door station** (unplug the monitor that has the network/Wi-Fi
   connection for ~10 s, then power it back on). This is the key step: the monitor
   fetches its discovery blob and IoT shadow **when it boots**, and the add-on
   captures them as they pass through. Watch the log for:
   - `discovery captured from real cloud and cached`
   - `learned device id from topic ...`
   - `shadow captured from real cloud (serverHost rewritten to us)`

   > **Why a full reboot, not just a Wi-Fi toggle?** A plain MQTT reconnect (what
   > a Wi-Fi toggle or an add-on restart causes) only re-learns the **device id**
   > — you'll see `devid` fill in at `/status` but `have_discovery` and
   > `have_shadow` stay `false`. The discovery query (HTTPS) and the shadow fetch
   > only happen on a **boot/provision**, so a power-cycle is what completes
   > bootstrap.
4. **Make one test call** from the street panel. The snapshot upload path gets
   exercised and you should see `DOORBELL CALL detected` and `snapshot saved`.
5. When all three are captured you'll see `BOOTSTRAP COMPLETE … Now serving
   OFFLINE`. Confirm at `http://<HA-IP>:8099/status`: `"mode": "offline"`,
   `"have_discovery": true`, `"have_shadow": true`, a non-empty `"devid"`.

## 4. Offline is automatic

With `auto_offline` on, the add-on switches to offline by itself the moment
bootstrap captures everything, and **stays offline across restarts** (it writes a
`.captured` marker) — you can leave `mode: bootstrap`. From then on it never
contacts the internet.

> If you turn `auto_offline` off, switch it yourself: set `mode: offline` and
> restart the add-on.

The captured discovery and shadow are in `/config/data` inside the add-on.
Find them in the add-on's public configuration folder under `app_configs`
(formerly `addon_configs`). Keep a private backup. TLS files are in
`ssl/golmar_local_cloud/`.

## 5. Home Assistant entities (the `golmar_local` integration)

You can install this **as soon as the add-on is started** (even before bootstrap
finishes — it will simply report `mode: bootstrap` until you complete step 3).

Install the integration via **HACS** (Custom repositories → add this repo as an
*Integration* → install → **restart Home Assistant**). The add-on announces
itself, so **Golmar Local** is usually **offered automatically** under Settings →
Devices & services (just confirm). If not, add it manually (**Add integration →
Golmar Local**); its first screen asks for the add-on's **control API**:

| Field | Value |
|---|---|
| Host | your **Home Assistant host IP** (e.g. `192.168.1.x`; `homeassistant.local` also works) |
| Port | `8099` |

It adds, with no YAML:

- an **event** entity for the doorbell (fires on a call) — pair it with HA's
  native doorbell notifications,
- an **image** entity with the caller snapshot (it waits for the upload and
  retries, so it is never empty),
- a **binary_sensor** for the call state,
- a **button** to wake the monitor's video channel,
- an **Open door** button — *only* when you've set a `device_password` (see
  "Opening the door" below),
- a **camera** entity with the live video — *only* when you've set a
  `device_password` (see "Live video" below),
- diagnostic sensors (reconnect age, mode, device id).

> **Door-opening** and **live video** are both built in (see "Opening the door"
> and "Live video" below): a local, clean-room reimplementation of the monitor's
> own protocols — no cloud, no vendor code.

> **Integration icon.** The brand icon ships inside the integration
> (`custom_components/golmar_local/brand/`) and shows up automatically on **Home
> Assistant 2026.3+** (no `home-assistant/brands` entry needed). On older versions
> the integration simply shows a generic icon — everything else works the same.

## 6. Opening the door (optional)

The add-on can send the monitor a **local unlock** command — a direct HTTPS
request to its `/tdkcgi` endpoint on your LAN, with no cloud and no vendor code.

1. In the add-on options set **`device_password`** to your monitor's device
   password. (Optional: `monitor_ip` if auto-detection doesn't find it, and
   `door_channel` / `lock_number` if your unit isn't the default `1`/`1`.)
2. Restart the add-on, then **reload the Golmar Local integration** (or restart
   HA). An **Open door** button appears.
3. Press it to open. Because the monitor only answers while awake, `/open` wakes
   it and waits for its port first, so it can take a few seconds.

> **Where to find `device_password`:** it's your monitor's **bind code** — the
> short (~8-character) code on the device's **QR label** used to pair it in the
> **Quvii / G2Call+** app (also shown in the app under the device's details). It
> is *not* your Quvii/Golmar account password. If `video_auth_code` is set, its
> cloud-issued device code is used for device authentication for both features.
> An independently configured unlock password can be set with
> `door_unlock_password`.

> The header uses SHA-256 device authentication. `door_password_sha256` controls
> encoding of the unlock password in the request body. Already encoded codes
> are preserved. If your unit requires a plain unlock password, set it to `false`.
> Security: anyone who can reach the add-on's port 8099 can trigger `/open`, so
> keep the control API on a trusted LAN.

### Manual alternative (advanced)

If you prefer not to use the integration, wire it by hand against the control
API:

- `GET http://<HA-IP>:8099/ring` → `ON`/`OFF` (call in progress).
- `GET http://<HA-IP>:8099/last.jpg` → last caller snapshot (JPEG).
- `GET http://<HA-IP>:8099/reconnect_age` → seconds since the last MQTT re-link.
- `GET http://<HA-IP>:8099/wake` → ask the monitor to open its video channel.
- `GET http://<HA-IP>:8099/open` → open the door (only if `device_password` is
  set); replies `OK …` / `FAIL …`.
- `GET http://<HA-IP>:8099/stream.ts` → live video as MPEG-TS (only if
  `device_password` is set); one viewer at a time. Usable directly as a
  Generic Camera / go2rtc source if you prefer not to use the integration.
- `GET http://<HA-IP>:8099/status` → JSON health (now also `can_open`,
  `can_stream`, `monitor_ip`).

A minimal manual setup: a `command_line` binary sensor polling `/ring`, and an
automation that, on `ON`, fetches `/last.jpg` and sends a notification.
**Note the race:** the call event arrives ~0.3 s *before* the snapshot upload
finishes, so wait ~2 s (and retry until the JPEG is non-empty) before reading
`/last.jpg`.

## 7. Live video

The add-on serves the door station's **live H.264** as MPEG-TS over HTTP, and the
integration exposes it as a **camera** entity. This is a clean-room reimplementation
of the monitor's own local video protocol (the proprietary port **34567**) — no
cloud and no vendor code. The per-session stream key is read from the monitor
itself over its local CGI, so the whole path stays offline.

1. Set **`device_password`** in the add-on options (the same one used for the
   door), then restart the add-on and **reload the integration** (or restart HA).
   A **camera** entity appears (only while `can_stream` is true).
   If the CGI returns `401` with the label code, some firmware requires the
   device's cloud-issued `out-auth-code` instead. Set that 64-character hex
   value in the optional **`video_auth_code`** field for video and door authentication. The label
   code remains in `device_password`. The add-on does not obtain the cloud
   code automatically. Treat both values as secrets.

   An optional local tool can request the code from the Golmar cloud. From a
   clone of this repository, run `python tools/get_video_auth_code.py` and
   enter your G2Call+ account details when prompted. The password is hidden
   and is never saved. The tool writes the code to
   `~/.golmar-video-auth-code.txt` without printing it. Copy the file's contents
   to `video_auth_code` in the add-on options, restart the add-on, and delete
   the local file when finished. Do not share the code.

   If Pi-hole redirects `golmar.qvcloud.net` to Home Assistant, provide the
   cloud's public IP with `--cloud-ip`. On Windows PowerShell, for example,

   ```powershell
   $cloudIp = Resolve-DnsName golmar.qvcloud.net -Server 1.1.1.1 -Type A |
     Where-Object Type -eq A | Select-Object -First 1 -ExpandProperty IPAddress
   python tools/get_video_auth_code.py --cloud-ip $cloudIp
   ```

   The tool verifies the cloud certificate against a pinned fingerprint before
   sending credentials. It stops if the fingerprint changes. The cloud login
   and device-list flow follows the Golmar client documented by
   [Pablo Pazos](https://github.com/pablopr/homeassistant-golmar), with the MIT
   notice in `tools/THIRD_PARTY_NOTICES.txt`.
2. Open the camera in Home Assistant. The add-on wakes the monitor, holds its
   media slot while you watch, and streams; it stops when you close the view.

Notes:

- **One viewer at a time** — the monitor has a single media slot, so a second
  viewer gets a "busy" response until the first one stops.
- It can take a few seconds to start, because the monitor has to wake first.
- Defaults target the "low" substream (CIF, `video_channel: 1`,
  `video_stream: 2`). If your unit differs, change those in the add-on options.
- The live path needs `ffmpeg` and the `cryptography` module; both are bundled in
  the add-on image (the rest of the add-on is standard-library only).

## 8. Verify it all works

A quick end-to-end checklist once everything is set up:

1. **Add-on health** — open `http://<HA-IP>:8099/status` (or the diagnostic
   sensors). You want:
   - `"mode": "offline"`, `"have_discovery": true`, `"have_shadow": true`,
   - a non-empty `"devid"` and a low `"reconnect_age"` (seconds, not `99999`),
   - `"monitor_ip"` filled in (auto-detected from the monitor's connection),
   - `"can_open": true` and `"can_stream": true` if you set `device_password`.

   > `reconnect_age: 99999` or an empty `monitor_ip` means the monitor isn't
   > talking to the add-on yet — re-check your DNS rewrites (step 2) and that you
   > power-cycled the monitor (step 3).

2. **Doorbell** — make a call from the street panel. The `event` entity fires and
   the `image` entity shows the caller within a couple of seconds.
3. **Live video** — open the **camera** entity. It wakes the monitor and starts
   streaming within a few seconds (one viewer at a time).
4. **Door** — press the **Open door** button. (It physically releases the latch —
   test when it's safe to.)

If any of door/video is missing as an entity, you set `device_password` after
adding the integration: **reload the integration** (Settings → Devices & services
→ Golmar Local → ⋮ → Reload) and they appear.

## Security considerations

> [!CAUTION]
> **Reaching the add-on is equivalent to holding a key to the door.** The control
> API on port `8099` has no login step — `/open` releases the latch, and
> `/stream.ts` / `/last.jpg` hand out the live video and the latest snapshot. The
> emulated discovery (`443`), MQTT (`1882`/`1884`) and the snapshot upload answer
> any client too. The only access control is whether the caller is on the
> network.

This setup **trusts your LAN**, the same assumption Home Assistant makes. Keep in
mind:

- **Never port-forward** `8099`, `443`, `1882`, `1884` or `53` to the internet.
  Keep the door station and the add-on on a trusted segment; ideally put the
  monitor on a firewalled IoT VLAN that can only reach the add-on.
- The captured data in the add-on's `/config/data` (discovery blob + IoT shadow) holds
  **device identifiers and possibly cloud credentials** — keep it private, don't
  publish it. `device_password` is a secret.
- This is **experimental, reverse-engineered software with no warranty**; it
  moves the device off the vendor cloud, so your network is the trust boundary.

See [SECURITY.md](../SECURITY.md) for the full policy and how to report issues.

## Troubleshooting

- **Monitor won't re-link after an add-on restart** (`reconnect_age` stays
  `99999` for many minutes): toggle the monitor's **Wi-Fi** off/on. A full power
  cycle is a last resort. Avoid restarting the add-on repeatedly in a row.
- **TLS FAILED (monitor rejects cert)** in the log: check the TLS files under
  `ssl/golmar_local_cloud/`. Back up both files before replacing the pair.
  See the add-on documentation for migration and regeneration details.
- **No doorbell event on a call**: confirm `mode: offline`, `devid` is set
  (`/status`), and that you completed bootstrap (`have_shadow: true`). Set
  `verbose: true` temporarily to see the MQTT traffic in the log.
- **Snapshot missing from the notification**: you probably read `/last.jpg` too
  early — add the ~2 s wait + retry described above.
- **No camera / Open door entity**: the add-on needs `device_password` set
  (`/status` → `can_stream`/`can_open` must be `true`), then **reload the
  integration**. Check the entities aren't disabled in the entity settings.
- **Camera stays idle or errors**: the monitor has **one media slot** — close any
  other viewer first. It can take a few seconds to wake. If it never starts, check
  the add-on log (`/stream.ts`): `monitor asleep` means the wake didn't reach the
  monitor (DNS/bootstrap), `could not read stream key` means the local CGI didn't
  answer (wrong `device_password`). If video is distorted, try `video_stream: 1`
  (main stream) / a different `video_channel`.
- **Open door replies `FAIL`**: usually a wrong `device_password` or hashing mode
  — try `door_password_sha256: false`, and set `door_channel` / `lock_number` to
  match your unit.
