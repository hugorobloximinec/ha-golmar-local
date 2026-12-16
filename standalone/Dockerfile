# Standalone image (no Home Assistant add-on / Supervisor needed).
# Build context must be the REPOSITORY ROOT so the emulator is in reach:
#   docker compose -f standalone/docker-compose.yml up -d --build
FROM python:3.12-alpine

RUN apk add --no-cache openssl dnsmasq iproute2

COPY golmar-local-cloud/emulator/qvemu.py /opt/qvemu.py
COPY standalone/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

ENTRYPOINT ["/entrypoint.sh"]
