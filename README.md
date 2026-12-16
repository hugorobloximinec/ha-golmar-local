# ha-golmar-local

Keep a **Golmar ART4HW / G2Call+** video door station (a "Quvii" device) working
**fully offline**, with no dependency on the `*.qvcloud.net` cloud — while still
getting the live video, door opening and a **doorbell push notification with the
caller's snapshot** in Home Assistant.

> ⚠️ **Not affiliated with Golmar or Quvii.** This is an independent
> interoperability project for use with **your own hardware** on **your own
> network**. It ships **no** device data, no credentials, no vendor code and no
> vendor binaries. See [docs/LEGAL.md](docs/LEGAL.md).

## Why

These monitors depend on the vendor cloud for discovery, MQTT and the doorbell
snapshot upload. If the cloud goes away (or you simply want a local-only home),
the convenience features stop. This project re-implements, locally, only the
small slice of that cloud the monitor needs, so the device keeps working without
ever talking to the internet.

The physical doorbell (street panel → monitor over the G2+ bus) **always rings**
regardless of any of this — that path is independent of the cloud. What this
project restores is the *digital* side: the call event, the snapshot and video
access in Home Assistant.

## How it works

```
 Street panel ──G2+ bus──> Monitor ───────────────┐  (monitor thinks it has cloud)
                                                   │
   DNS *.qvcloud.net ──rewrite──> Golmar Local Cloud add-on
                                   ├─ 443        TLS discovery (/mst/query)
                                   ├─ 1882/1884  MQTT broker (emulated)
                                   ├─ 443 PUT    fake-S3: receives the snapshot
                                   └─ 8099       HTTP control API
                                                   │
   Home Assistant ── golmar_local integration ─────┘
       event (doorbell) · image (snapshot) · camera · button (open) · binary_sensor
```

Two pieces, in this one repo:

- **`golmar-local-cloud/`** — a Home Assistant **add-on** (Docker) that runs the
  local-cloud emulator. It needs privileged ports (notably **443**) and its own
  networking, which is why it is an add-on and not part of the integration.
- **`custom_components/golmar_local/`** — a **HACS integration** that exposes the
  Home Assistant entities and talks to the add-on. *(In progress — phase 2.)*

### The key technical points

- The monitor requires the MQTT **SUBACK to grant QoS1** (`0x01`), exactly like
  the real cloud; granting QoS0 stops it from provisioning its IoT subsystem.
- On a call the monitor publishes a `dev-report-alarm-v2` event (**event 19** =
  doorbell) and uploads a JPEG snapshot via an AWS-SigV4 `PUT`. The emulator
  accepts any signature, de-chunks the `aws-chunked` body and serves the image.
- Nothing device-specific is hard-coded. The device id is **learned** from the
  monitor's own MQTT topics, and the discovery blob + IoT shadow are **captured
  from your device** during a one-time *bootstrap*.

## Quick start

1. Install the **Golmar Local Cloud** add-on (Add-on Store → ⋮ → Repositories →
   add this repo's URL → install *Golmar Local Cloud*).
2. Point your network DNS so the vendor hostnames resolve to your Home Assistant
   host IP (AdGuard Home / Pi-hole / router rewrites). See
   [docs/SETUP.md](docs/SETUP.md).
3. Run the add-on in **`bootstrap`** mode once, make a test call to capture the
   snapshot/alarm path, then switch it to **`offline`**.
4. *(Phase 2)* Add the **Golmar Local** integration and enjoy the entities.

Full, step-by-step instructions: **[docs/SETUP.md](docs/SETUP.md)**.

## Status / scope

- Reverse-engineered and tested against **ART4HW / G2Call+**. Other Quvii models
  or firmware versions may differ (event codes, topics, cert behaviour). Treat as
  **experimental** and report what you find.
- The live-video and local door-open paths are LAN-direct to the monitor; this
  repo focuses on the local-cloud side (doorbell event + snapshot + wake).

## License

[Apache-2.0](LICENSE).
