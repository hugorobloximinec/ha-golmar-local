#!/usr/bin/with-contenv bashio
# shellcheck shell=bash
set -e

export SUPERVISOR_DATA_DIR=/data
export GOLMAR_LEGACY_DATA_DIR=/data
export DATA_DIR=/config/data
export GOLMAR_CONFIG_FILE=/config/config.json
export TLS_CERT=/ssl/golmar_local_cloud/cert.pem
export TLS_KEY=/ssl/golmar_local_cloud/key.pem

# Prepare the user config and the TLS pair before starting the emulator.
python3 /opt/golmar_config.py prepare
get_option() { python3 /opt/golmar_config.py get "$1" "$2"; }
DHOST="$(get_option discovery_host golmar.qvcloud.net)"
BHOST="$(get_option broker_host mqttsr1.qvcloud.net)"
UPSTREAM="$(get_option upstream_dns 1.1.1.1)"

# Our LAN IP (host networking => this is the Home Assistant host IP).
HOSTIP="$(get_option server_ip '')"
if [ -z "${HOSTIP}" ] || [ "${HOSTIP}" = "null" ]; then
    # Read the complete output. Exiting awk early can give ip SIGPIPE under
    # pipefail, aborting startup even though the route was found.
    HOSTIP="$(ip route get 1.1.1.1 2>/dev/null | awk '{for(i=1;i<=NF;i++) if($i=="src" && !found){print $(i+1); found=1}}')"
fi
bashio::log.info "LAN IP: ${HOSTIP:-unknown}"

# Preflight: warn clearly if a required port is already taken on the host.
port_busy() { ss -lntu 2>/dev/null | awk -v port="$1" '$5 ~ ("[:.]" port "$") {found=1} END {exit !found}'; }
if port_busy 443; then
    bashio::log.fatal "Port 443 is already in use on this host. It is REQUIRED (the"
    bashio::log.fatal "device hard-codes discovery on 443). Free it (e.g. move your"
    bashio::log.fatal "NGINX/SSL proxy), or run the emulator on a dedicated IP using"
    bashio::log.fatal "the standalone docker-compose. Aborting."
    exit 1
fi

# Optional built-in DNS: answer the vendor hostnames -> us, forward the rest.
# Removes the need for AdGuard/Pi-hole rewrites; just point your clients' DNS here.
if [ "$(get_option dns_server false)" = "true" ]; then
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

bashio::log.info "Starting Golmar local cloud emulator (mode=$(get_option mode bootstrap))..."
exec python3 /opt/qvemu.py
