# Golmar Local Cloud (add-on)

Local emulator of the Golmar/Quvii cloud for a door station you own. See the
repository [README](https://github.com/USER/ha-golmar-local) and
[setup guide](https://github.com/USER/ha-golmar-local/blob/main/docs/SETUP.md)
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
| `mode` | `offline` | `bootstrap` = proxy to the real cloud once and capture your device's discovery + shadow; `offline` = fully local, normal running mode. |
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

## Typical flow

1. `mode: bootstrap`, start, reconnect the monitor's Wi-Fi, make one test call.
2. Verify at `http://<HA-IP>:8099/status` that `have_discovery`, `have_shadow`
   are `true` and `devid` is set.
3. `mode: offline`, restart. Done — no more internet contact.

## Control API (port 8099)

`/ring`, `/last.jpg`, `/reconnect_age`, `/wake`, `/status`. Used by the
`golmar_local` integration (and usable from manual automations).

## Data & privacy

Everything device-specific (certificate, learned device id, captured discovery
blob and IoT shadow, snapshots) is stored under the add-on's `/data` directory
only. It contains identifiers and cloud tokens — **never** publish it.
