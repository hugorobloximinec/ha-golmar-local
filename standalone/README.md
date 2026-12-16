# Standalone deployment (without the Home Assistant add-on)

Use this if you cannot free **port 443** on your Home Assistant host, if you want
the emulator to have its **own LAN IP** (e.g. running on a NAS), or if you simply
prefer plain Docker. The Home Assistant `golmar_local` integration still works —
point it at this container's host/IP and port `8099`.

## Run

From the **repository root**:

```bash
docker compose -f standalone/docker-compose.yml up -d --build
docker logs -f golmar-local-cloud
```

Captured data, the certificate and snapshots live in `standalone/data/` — keep it
private and backed up, and never commit it.

## Networking: pick one

- **Option A — host networking** (default in the compose file): simplest, but the
  host must have **port 443 free**. Point your DNS rewrites for
  `golmar.qvcloud.net` and `mqttsr1.qvcloud.net` at the host IP. For the call
  snapshot, also rewrite your device's object-store host (the `serverHost` in the
  captured shadow, e.g. `<bucket>.s3.<region>.amazonaws.com`), or just use the
  built-in DNS below, which handles it for you.
- **Option B — macvlan / dedicated IP**: the container gets its own LAN IP, so
  443 never clashes. Edit the commented `networks:` block (parent interface,
  subnet, gateway and `ipv4_address`), and point your DNS rewrites at that IP.
  Note: with macvlan, the Docker **host itself** cannot reach the container's IP
  — test from another machine (e.g. your Home Assistant box).

## Built-in DNS (optional)

Set `DNS_SERVER: "true"` to make the container answer the vendor hostnames
**and the cloud object store** (AWS S3 / Aliyun OSS, for the call snapshot)
itself, and forward everything else to `UPSTREAM_DNS`. Then point your clients'
(or the monitor's) DNS at this container instead of maintaining AdGuard/Pi-hole
rewrites. Needs port 53.

## Bootstrap

Start in `MODE: bootstrap` (the default). Reconnect the monitor and make one test
call; once the discovery blob + shadow + device id are captured it switches to
**offline** automatically and stays offline across restarts. Check progress at
`http://<ip>:8099/status`.
