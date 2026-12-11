ARG BUILD_FROM=ghcr.io/fhem/fhem-minimal-docker:5-bookworm
FROM $BUILD_FROM

# FHEM data lives in /opt/fhem, mounted persistently via the 'data' map in config.yaml

EXPOSE 8083

# Use the default FHEM entrypoint