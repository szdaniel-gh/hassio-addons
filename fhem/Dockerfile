ARG BUILD_FROM=ghcr.io/fhem/fhem-minimal-docker:5-bookworm
FROM $BUILD_FROM

# FHEM data lives in /opt/fhem, mounted persistently via the 'data' map in config.yaml

EXPOSE 8083

# Apply add-on web credentials before FHEM starts (see pre-start.sh)
COPY pre-start.sh /docker/pre-start.sh
RUN chmod +x /docker/pre-start.sh

# Use the default FHEM entrypoint