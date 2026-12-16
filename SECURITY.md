# Security policy

`ha-golmar-local` is an independent, **experimental** interoperability project
for Golmar / Quvii video door stations. Please read this before deploying it.

## Trust model (important)

This project is **local-first and trusts your LAN**, the same assumption Home
Assistant itself makes. In particular:

- **The add-on's control API (TCP `8099`) has no authentication.** Its routes
  include **`/open` — which physically unlocks your door** — plus `/stream.ts`
  (live video), `/wake`, `/last.jpg` and `/status`. Anyone who can reach port
  `8099` on the Home Assistant host can open the door and view the camera, with
  no credentials.
- The emulated cloud (TLS discovery on `443`, the MQTT broker on `1882`/`1884`,
  and the snapshot upload) does **not** authenticate callers either; it accepts
  any device/signature by design, so your monitor can talk to it.

### Hardening / what you must do

- **Do not expose any of these ports to the internet.** Never port-forward
  `8099`, `443`, `1882`, `1884` or `53` (the optional built-in DNS) to the WAN.
- Keep the door station and the add-on on a **trusted network segment** — ideally
  isolate the door station in a firewalled IoT VLAN that can only reach the
  add-on.
- Treat `device_password` (the monitor's bind code) as a **secret**.
- The data captured during bootstrap (the add-on's `/data`: discovery blob and
  IoT shadow) contains **device identifiers and possibly cloud credentials** —
  keep it private and never publish it. The repository `.gitignore` already
  excludes these files, the generated TLS certificates and call snapshots.

## Supported versions

Only the **latest release** is supported. This is experimental software,
reverse-engineered against the **ART4HW / G2Call+**, provided **with no
warranty**. It deliberately moves the device off the vendor cloud; use it at your
own risk on your own hardware and network.

## Reporting a vulnerability

Please report security issues **privately**, not in a public issue:

- Preferred: open a private **GitHub Security Advisory** on this repository
  (**Security → Report a vulnerability**).

Include steps to reproduce and the affected version. This is a hobby project
maintained in spare time, so responses are best-effort.
