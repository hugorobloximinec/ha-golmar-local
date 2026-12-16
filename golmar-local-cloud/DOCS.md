# Golmar Local Cloud (add-on)

Local emulator of the Golmar/Quvii cloud for a door station you own. See the
repository [README](https://github.com/santirguez/ha-golmar-local) and
[setup guide](https://github.com/santirguez/ha-golmar-local/blob/main/docs/SETUP.md)
for the full picture; this page documents the add-on options only.

> Not affiliated with Golmar/Quvii. Ships no device data. Use only with your own
> hardware. See the repository's `docs/LEGAL.md`.

## Before starting

Create DNS rewrites so `golmar.qvcloud.net` and `mqttsr1.qvcloud.net` resolve to
your Home Assistant host IP. The add-on uses host networking and must be able to
bind **port 443**.

## Options

| Option | Default | Meaning |
|---|---|---|
| `mode` | `bootstrap` | `bootstrap` = proxy to the real cloud once and capture your device's discovery + shadow; `offline` = fully local. With `auto_offline` (default on) you can just leave it at `bootstrap`. |
| `auto_offline` | `true` | Once discovery + shadow + device id are captured, switch to offline automatically and stay offline across restarts (writes a `.captured` marker). |
| `dns_server` | `false` | Run a built-in DNS that answers the vendor hostnames → this host and forwards the rest. Removes the need for AdGuard/Pi-hole rewrites; point your clients' DNS here. Needs port 53. |
| `discovery_host` | `golmar.qvcloud.net` | Hostname the monitor uses for TLS discovery. Also where the snapshot is uploaded. |
| `broker_host` | `mqttsr1.qvcloud.net` | Hostname of the MQTT broker. |
| `upstream_dns` | `1.1.1.1` | Resolver used **only in bootstrap** to reach the real cloud despite your local DNS rewrite. |
| `oem` | (empty) | Optional OEM string for the P2P video wake. Leave empty unless live video needs it. |
| `server_ip` | (auto) | Force the local IP advertised in the P2P wake. Auto-detected if empty. |
| `force_query_delay_ms` | `15000` | Makes the monitor re-link quickly (needed for on-demand video). |
| `ring_seconds` | `30` | How long the call state stays `ON` after detection. |
| `wake_seconds` | `90` | Duration of a video "wake" window. |
| `puback` | `true` | Acknowledge the monitor's QoS1 publishes. |
| `verbose` | `false` | Log full MQTT/HTTP traffic (for debugging). |
| `device_password` | (empty) | **Door open.** Your monitor's device password. Leave empty to disable the open-door feature. When set, the add-on exposes `/open` and the integration adds an **Open door** button. |
| `monitor_ip` | (auto) | The door station monitor's LAN IP (for the local unlock). Auto-detected from the device's connection if empty. |
| `door_channel` | `1` | Door/channel number passed to the unlock command. |
| `lock_number` | `1` | Lock number passed to the unlock command. |
| `door_password_sha256` | `true` | Hash the body password with SHA-256 (required by most monitors). Set `false` only if yours expects a plain password. |

> **Door open** is a direct local HTTPS unlock (`/tdkcgi`) to the monitor — no
> cloud, no vendor code. The monitor only answers while awake, so `/open` wakes it
> and waits first (it can take a few seconds). After setting `device_password`,
> **reload the Golmar Local integration** (or restart HA) for the button to appear.
> Treat the control API as LAN-trusted: anyone who can reach port 8099 can ring
> `/open`.

## Typical flow

1. Leave `mode: bootstrap` (default), start, reconnect the monitor's Wi-Fi, make
   one test call.
2. Capture completes and it switches to **offline by itself** (see the log). Check
   `http://<HA-IP>:8099/status`: `mode` is `offline`, `have_discovery` and
   `have_shadow` are `true`, `devid` is set. No more internet contact.

The add-on announces itself, so the **Golmar Local** integration is usually
offered automatically under Settings → Devices & services (no manual host/port).

## Control API (port 8099)

`/ring`, `/last.jpg`, `/reconnect_age`, `/wake`, `/status`, and `/open` (door
unlock, only when `device_password` is set). Used by the `golmar_local`
integration (and usable from manual automations).

## Data & privacy

Everything device-specific (certificate, learned device id, captured discovery
blob and IoT shadow, snapshots) is stored under the add-on's `/data` directory
only. It contains identifiers and cloud tokens — **never** publish it.
