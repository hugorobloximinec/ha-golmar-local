ARG BUILD_FROM
FROM ${BUILD_FROM}

# Pure-stdlib emulator; python3 + openssl (self-signed cert) + iproute2 (host IP)
# + dnsmasq (optional built-in DNS).
RUN apk add --no-cache python3 openssl iproute2 dnsmasq

COPY emulator/qvemu.py /opt/qvemu.py
COPY run.sh /run.sh
RUN chmod a+x /run.sh

CMD [ "/run.sh" ]
