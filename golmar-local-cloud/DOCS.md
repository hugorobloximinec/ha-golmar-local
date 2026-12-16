# Golmar Local Cloud (add-on)

Local emulator of the Golmar/Quvii cloud for a door station you own. See the
repository [README](https://github.com/santirguez/ha-golmar-local) and
[setup guide](https://github.com/santirguez/ha-golmar-local/blob/main/docs/SETUP.md)
for the full picture; this page documents the add-on options only.

> Not affiliated with Golmar/Quvii. Ships no device data. Use only with your own
> hardware. See the repository's `docs/LEGAL.md`.

## Before starting

Make the monitor's DNS resolve the vendor cloud to your Home Assistant host IP.
Two ways:

- **Easiest (no AdGuard/Pi-hole):** set `dns_server: true` and point the monitor's
  DNS (via your router/DHCP) at the Home Assistant host. The add-on then answers
  the vendor hostnames **and** the cloud object store (AWS S3 / Aliyun OSS, where
  the doorbell snapshot is uploaded on a call) → this host, and forwards the rest.
- **Using AdGuard/Pi-hole:** add rewrites so `golmar.qvcloud.net` and
  `mqttsr1.qvcloud.net` resolve to your host IP. To also receive the call
  **snapshot**, add a rewrite for your device's object-store host (shown in the
  captured shadow as `serverHost`, e.g. `<bucket>.s3.<region>.amazonaws.com`).

The add-on uses host networking and must be able to bind **port 443**.

## Options

| Option | Default | Meaning |
|---|---|---|
| `mode` | `bootstrap` | `bootstrap` = proxy to the real cloud once and capture your device's discovery + shadow; `offline` = fully local. With `auto_offline` (default on) you can just leave it at `bootstrap`. |
| `auto_offline` | `true` | Once discovery + shadow + device id are captured, switch to offline automatically and stay offline across restarts (writes a `.captured` marker). |
| `dns_server` | `false` | Run a built-in DNS that answers the vendor hostnames **and the cloud object store** (AWS S3 / Aliyun OSS, for the call snapshot) → this host, and forwards the rest. Removes the need for AdGuard/Pi-hole rewrites; point your clients' DNS here. Needs port 53. |
| `discovery_host` | `golmar.qvcloud.net` | Hostname the monitor uses for TLS discovery. |
| `broker_host` | `mqttsr1.qvcloud.net` | Hostname of the MQTT broker. |
| `upstream_dns` | `1.1.1.1` | Resolver used **only in bootstrap** to reach the real cloud despite your local DNS rewrite. |
| `oem` | (empty) | Optional OEM string for the P2P video wake. Leave empty unless live video needs it. |
| `server_ip` | (auto) | Force the local IP advertised in the P2P wake. Auto-detected if empty. |
| `force_query_delay_ms` | `15000` | Makes the monitor re-link quickly (needed for on-demand video). |
| `ring_seconds` | `30` | How long the call state stays `ON` after detection. |
| `wake_seconds` | `90` | Duration of a video "wake" window. |
| `puback` | `true` | Acknowledge the monitor's QoS1 publishes. |
| `verbose` | `false` | Log full MQTT/HTTP traffic (for debugging). |
| `device_password` | (empty) | **Door open + live video.** Your monitor's **bind code** — the ~8-char code on the device's QR label / shown in the Quvii/G2Call+ app under the device details (not your account password). Leave empty to disable both features. When set, the add-on exposes `/open` and `/stream.ts` and the integration adds an **Open door** button and a **camera**. |
| `monitor_ip` | (auto) | The door station monitor's LAN IP (for the local unlock). Auto-detected from the device's connection if empty. |
| `door_channel` | `1` | Door/channel number passed to the unlock command. |
| `lock_number` | `1` | Lock number passed to the unlock command. |
| `door_password_sha256` | `true` | Hash the body password with SHA-256 (required by most monitors). Set `false` only if yours expects a plain password. |
| `video_channel` | `1` | **Live video.** Camera channel (`idc`) for the live stream. |
| `video_stream` | `2` | Sub-stream selector (`ids`): `2` = "low" (CIF). Try `1` for the main stream. |
| `stream_port` | `34567` | The monitor's local video port (hard-coded on these units; rarely changed). |
| `video_audio` | `true` | Mux the door station's audio (G.711 A-law → AAC) into the live stream so you can hear the caller. Set `false` for video only. |

> **Door open** is a direct local HTTPS unlock (`/tdkcgi`) to the monitor — no
> cloud, no vendor code. The monitor only answers while awake, so `/open` wakes it
> and waits first (it can take a few seconds). After setting `device_password`,
> **reload the Golmar Local integration** (or restart HA) for the button to appear.
> Treat the control API as LAN-trusted: anyone who can reach port 8099 can ring
> `/open`.
>
> **Live video** uses the same `device_password`: the add-on reads a per-session
> key from the monitor over its local CGI, opens the monitor's own video protocol
> (port `34567`, clean-room reimplementation) and serves it as MPEG-TS at
> `/stream.ts`, **with the caller's audio** (the station's G.711 A-law transcoded
> to AAC; turn it off with `video_audio: false`); the integration exposes it as a
> **camera**. On demand and **one viewer at a time** (the monitor has a single
> media slot). Needs `ffmpeg` + `cryptography`, both bundled in the image.

## Typical flow

1. Leave `mode: bootstrap` (default), start, reconnect the monitor's Wi-Fi, make
   one test call.
2. Capture completes and it switches to **offline by itself** (see the log). Check
   `http://<HA-IP>:8099/status`: `mode` is `offline`, `have_discovery` and
   `have_shadow` are `true`, `devid` is set. No more internet contact.

The add-on announces itself, so the **Golmar Local** integration is usually
offered automatically under Settings → Devices & services (no manual host/port).

## Control API (port 8099)

`/ring`, `/last.jpg`, `/reconnect_age`, `/wake`, `/status`, `/open` (door
unlock) and `/stream.ts` (live MPEG-TS) — the last two only when
`device_password` is set. Used by the `golmar_local` integration (and usable from
manual automations or as a Generic Camera / go2rtc source).

## Data & privacy

Everything device-specific (certificate, learned device id, captured discovery
blob and IoT shadow, snapshots) is stored under the add-on's `/data` directory
only. It contains identifiers and cloud tokens — **never** publish it.
