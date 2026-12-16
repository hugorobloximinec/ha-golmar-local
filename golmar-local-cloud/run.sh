#!/usr/bin/with-contenv bashio
# shellcheck shell=bash
set -e

CERT=/data/cert.pem
KEY=/data/key.pem
DHOST="$(bashio::config 'discovery_host')"
BHOST="$(bashio::config 'broker_host')"
UPSTREAM="$(bashio::config 'upstream_dns')"

# Our LAN IP (host networking => this is the Home Assistant host IP).
HOSTIP="$(bashio::config 'server_ip')"
if [ -z "${HOSTIP}" ] || [ "${HOSTIP}" = "null" ]; then
    HOSTIP="$(ip route get 1.1.1.1 2>/dev/null | awk '{for(i=1;i<=NF;i++) if($i=="src"){print $(i+1); exit}}')"
fi
bashio::log.info "LAN IP: ${HOSTIP:-unknown}"

# One self-signed certificate, generated at home. The monitor does not validate
# the CA, so the common name is cosmetic. It never leaves the data dir.
if [ ! -f "${CERT}" ] || [ ! -f "${KEY}" ]; then
    bashio::log.info "Generating self-signed TLS certificate (first run)..."
    openssl req -x509 -newkey rsa:2048 -nodes \
        -keyout "${KEY}" -out "${CERT}" -days 3650 \
        -subj "/CN=${DHOST:-golmar.qvcloud.net}" \
        -addext "subjectAltName=DNS:${DHOST:-golmar.qvcloud.net},DNS:${BHOST:-mqttsr1.qvcloud.net},DNS:*.qvcloud.net,DNS:*.amazonaws.com,DNS:*.aliyuncs.com" >/dev/null 2>&1
fi

# Preflight: warn clearly if a required port is already taken on the host.
port_busy() { ss -lntu 2>/dev/null | awk '{print $5}' | grep -qE "[:.]$1\$"; }
if port_busy 443; then
    bashio::log.fatal "Port 443 is already in use on this host. It is REQUIRED (the"
    bashio::log.fatal "device hard-codes discovery on 443). Free it (e.g. move your"
    bashio::log.fatal "NGINX/SSL proxy), or run the emulator on a dedicated IP using"
    bashio::log.fatal "the standalone docker-compose. Aborting."
    exit 1
fi

# Optional built-in DNS: answer the vendor hostnames -> us, forward the rest.
# Removes the need for AdGuard/Pi-hole rewrites; just point your clients' DNS here.
if bashio::config.true 'dns_server'; then
    if port_busy 53; then
        bashio::log.warning "dns_server is on but port 53 is busy; skipping the DNS server."
    else
        bashio::log.info "Starting built-in DNS: ${DHOST}, ${BHOST} and the cloud object store -> ${HOSTIP}"
        cat > /etc/dnsmasq.conf <<EOF
no-resolv
no-hosts
server=${UPSTREAM:-1.1.1.1}
address=/${DHOST}/${HOSTIP}
address=/${BHOST}/${HOSTIP}
# On a call the monitor uploads the doorbell snapshot over HTTPS to the vendor's
# cloud object store (AWS S3 in the EU region, Aliyun OSS in CN). Point those at
# us too so the photo reaches the built-in fake-S3 with no AdGuard/Pi-hole
# rewrite. Safe: the monitor is a dedicated device that only ever talks to its
# own vendor cloud, so catching all of amazonaws.com / aliyuncs.com is fine.
address=/amazonaws.com/${HOSTIP}
address=/aliyuncs.com/${HOSTIP}
EOF
        dnsmasq --conf-file=/etc/dnsmasq.conf --keep-in-foreground &
    fi
fi

bashio::log.info "Starting Golmar local cloud emulator (mode=$(bashio::config 'mode'))..."
export DATA_DIR=/data
export TLS_CERT="${CERT}"
export TLS_KEY="${KEY}"
exec python3 /opt/qvemu.py
