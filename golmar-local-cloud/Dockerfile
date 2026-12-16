ARG BUILD_FROM
FROM ${BUILD_FROM}

# Pure-stdlib emulator; only python3 + openssl (for the self-signed cert) needed.
RUN apk add --no-cache python3 openssl

COPY emulator/qvemu.py /opt/qvemu.py
COPY run.sh /run.sh
RUN chmod a+x /run.sh

CMD [ "/run.sh" ]
