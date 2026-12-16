# Legal notice & disclaimer

**This project is not affiliated with, authorized by, endorsed by, or in any way
officially connected to Golmar, Quvii, or any of their subsidiaries or
affiliates.** The names "Golmar" and "Quvii" are the property of their respective
owners and are used here only for identification and interoperability purposes
(nominative use).

## What this project is

An independent, clean-room re-implementation of the minimal network protocols a
video door station you **own** uses — the traffic it exchanges with its vendor
cloud, the local HTTPS command that releases its door latch, and the local video
protocol it serves on your LAN — created so that the device you bought keeps
working on your own local network. It contains no vendor code: each protocol is
reimplemented independently from its observable behaviour, and the live-video
stream key is read from your own device over its local interface at view time.
This is a lawful interoperability goal in many jurisdictions, but laws differ — it
is your responsibility to ensure your use is legal where you are.

## What this project does NOT contain or distribute

- No vendor source code, firmware, or binaries.
- No vendor cryptographic keys, certificates, or signing material.
- No account credentials, device passwords, bind codes, or tokens.
- No captured device data (device ids, "shadows", discovery blobs, snapshots).

Everything device-specific is generated or captured **on your own hardware, on
your own network**, at setup time, and is stored only in the add-on's private,
git-ignored data directory. Do not commit or publish any of it.

## Use conditions

- Use **only** with hardware you own and are authorized to operate.
- Do **not** use it to access, intercept, or interfere with devices, accounts,
  or networks that are not yours.
- Provided **"as is", without warranty of any kind**, under the terms of the
  [Apache-2.0](../LICENSE) license. The authors are not liable for any damage,
  loss of functionality, security exposure, or breach of a third party's terms
  of service resulting from its use.

## Terms of service

Running a local emulator instead of the vendor cloud, and redirecting your own
device's traffic on your own network, may be contrary to the vendor's terms of
service. You accept any such risk. If in doubt, consult the vendor's terms and
your local law.
