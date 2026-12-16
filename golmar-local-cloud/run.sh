#!/usr/bin/with-contenv bashio
# shellcheck shell=bash
set -e

CERT=/data/cert.pem
KEY=/data/key.pem

# One self-signed certificate, generated at home. The monitor does not validate
# the CA, so the common name is cosmetic. It never leaves the data dir.
if [ ! -f "${CERT}" ] || [ ! -f "${KEY}" ]; then
    bashio::log.info "Generating self-signed TLS certificate (first run)..."
    DHOST="$(bashio::config 'discovery_host')"
    openssl req -x509 -newkey rsa:2048 -nodes \
        -keyout "${KEY}" -out "${CERT}" -days 3650 \
        -subj "/CN=${DHOST:-golmar.qvcloud.net}" >/dev/null 2>&1
fi

bashio::log.info "Starting Golmar local cloud emulator (mode=$(bashio::config 'mode'))..."
export DATA_DIR=/data
export TLS_CERT="${CERT}"
export TLS_KEY="${KEY}"
exec python3 /opt/qvemu.py
