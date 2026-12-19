#!/bin/sh
# Standalone entrypoint: generate the self-signed cert, optionally start the
# built-in DNS, then run the emulator. Config comes from environment variables
# (the emulator reads UPPER_CASE env overrides).
set -e

DATA="${DATA_DIR:-/data}"
mkdir -p "$DATA"
CERT="${TLS_CERT:-$DATA/cert.pem}"
KEY="${TLS_KEY:-$DATA/key.pem}"
DHOST="${DISCOVERY_HOST:-golmar.qvcloud.net}"
BHOST="${BROKER_HOST:-mqttsr1.qvcloud.net}"
UP="${UPSTREAM_DNS:-1.1.1.1}"

if [ ! -f "$CERT" ] || [ ! -f "$KEY" ]; then
    echo "Generating self-signed TLS certificate (first run)..."
    openssl req -x509 -newkey rsa:2048 -nodes \
        -keyout "$KEY" -out "$CERT" -days 3650 -subj "/CN=$DHOST" \
        -addext "subjectAltName=DNS:$DHOST,DNS:$BHOST,DNS:*.qvcloud.net,DNS:*.amazonaws.com,DNS:*.aliyuncs.com" >/dev/null 2>&1
fi

if [ "$DNS_SERVER" = "true" ] || [ "$DNS_SERVER" = "1" ]; then
    HOSTIP="${SERVER_IP:-$(ip route get 1.1.1.1 2>/dev/null | awk '{for(i=1;i<=NF;i++) if($i=="src"){print $(i+1); exit}}')}"
    echo "Built-in DNS: $DHOST, $BHOST -> $HOSTIP (forwarding rest to $UP)"
    # The call snapshot is uploaded to the vendor's object store (AWS S3 / Aliyun
    # OSS); catch those too so the photo reaches the fake-S3 with no extra rewrite.
    printf 'no-resolv\nno-hosts\nserver=%s\naddress=/%s/%s\naddress=/%s/%s\n' \
        "$UP" "$DHOST" "$HOSTIP" "$BHOST" "$HOSTIP" > /etc/dnsmasq.conf
    if [ "${MODE:-offline}" != "online" ]; then
        printf 'address=/amazonaws.com/%s\naddress=/aliyuncs.com/%s\n' \
            "$HOSTIP" "$HOSTIP" >> /etc/dnsmasq.conf
    fi
    dnsmasq --conf-file=/etc/dnsmasq.conf --keep-in-foreground &
fi

export TLS_CERT="$CERT" TLS_KEY="$KEY" DATA_DIR="$DATA"
exec python3 /opt/qvemu.py
