ARG BUILD_FROM=ghcr.io/fhem/fhem-minimal-docker:5-bookworm
FROM $BUILD_FROM

# FHEM data persists in /opt/fhem (mapped to /share on host)
VOLUME /opt/fhem

EXPOSE 8083

# Use the default FHEM entrypoint