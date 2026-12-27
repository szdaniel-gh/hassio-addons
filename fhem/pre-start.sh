#!/bin/sh
# Apply add-on web credentials (fhem_user/fhem_password) to FHEM.
# Installed as /docker/pre-start.sh by the Dockerfile; the fhem-docker
# entrypoint runs it before FHEM starts, so it edits fhem.cfg directly
# instead of going through the (then unauthenticated) HTTP API.
# Runs on every start: replaces the previously managed allowedWEB lines,
# so changing or clearing the credentials takes effect on restart.
# The password is stored only as a salted SHA256 hash (same format as
# `set allowedWEB basicAuth`), never in plain text.

OPTIONS_FILE=${OPTIONS_FILE:-/data/options.json}
FHEM_DIR=${FHEM_DIR:-/opt/fhem}
CONFIG=${CONFIG:-fhem.cfg}
FHEM_DEVICE=${FHEM_DEVICE:-/dev/ttyUSB0}
OLD_DEVICE_PATH=/dev/serial/by-id/usb-FTDI_FT232R_USB_UART_A50285BI-if00-port0
cfg="$FHEM_DIR/$CONFIG"

# FHEM runs as the fhem user, but the Supervisor-mapped device node is not
# guaranteed to be group dialout inside the container, so make it accessible.
# Try chmod first; if the node is on a read-only mount (Supervisor bind
# mount), fall back to adding fhem to the node's group instead.
# Only the mapped device is affected. Skip if the device is absent.
if [ -e "$FHEM_DEVICE" ]; then
  mode=$(stat -c %a "$FHEM_DEVICE" 2>/dev/null)
  case "$mode" in
    *6|*7) echo "pre-start: $FHEM_DEVICE already accessible (mode=$mode)" ;;
    *)
      if chmod 666 "$FHEM_DEVICE" 2>/dev/null; then
        echo "pre-start: made $FHEM_DEVICE accessible (chmod 666)"
      else
        gid=$(stat -c %g "$FHEM_DEVICE" 2>/dev/null)
        echo "pre-start: cannot chmod $FHEM_DEVICE (mode=$mode gid=$gid), adding fhem to node group"
        if [ -n "$gid" ]; then
          getent group "$gid" >/dev/null || groupadd --non-unique -g "$gid" "devicegrp$gid"
          usermod --append --groups "$gid" fhem && echo "pre-start: fhem added to group $gid"
        fi
      fi
      ;;
  esac
else
  echo "pre-start: device $FHEM_DEVICE not present, skipping"
fi

# Self-test: open the device as the fhem user, the way FHEM will.
# Distinguishes policy denials (Permission denied) from a missing
# device (No such device or address, on a node with no hardware behind it).
if [ -e "$FHEM_DEVICE" ]; then
  echo "pre-start: device check: $(ls -l "$FHEM_DEVICE" 2>&1)"
  echo "pre-start: fhem user: $(id fhem 2>&1)"
  if su fhem -c "exec 3<> $FHEM_DEVICE" 2>/tmp/fhem-device-open.err; then
    echo "pre-start: fhem can open $FHEM_DEVICE"
  else
    echo "pre-start: fhem CANNOT open $FHEM_DEVICE: $(cat /tmp/fhem-device-open.err)"
  fi
fi

# Point FHEM at the fixed container path: the device is mapped to
# $FHEM_DEVICE inside the container, so rewrite any stale by-id
# references in fhem.cfg (e.g. the CUL868 define).
if [ -f "$cfg" ] && [ "$FHEM_DEVICE" != "$OLD_DEVICE_PATH" ]; then
  sed -i "s|$OLD_DEVICE_PATH|$FHEM_DEVICE|g" "$cfg"
fi

[ -f "$OPTIONS_FILE" ] || exit 0

user=$(jq -r '.fhem_user // ""' "$OPTIONS_FILE" 2>/dev/null) || exit 0
password=$(jq -r '.fhem_password // ""' "$OPTIONS_FILE" 2>/dev/null) || exit 0

[ -f "$cfg" ] || exit 0

# Drop previously managed auth lines, keeping any other allowedWEB attrs.
sed -i -E '/^(define allowedWEB |attr allowedWEB (basicAuth|validFor) )/d' "$cfg"

[ -n "$user" ] && [ -n "$password" ] || exit 0

hash=$(USER="$user" PASS="$password" perl -MDigest::SHA -e \
  'my $salt = sprintf "%08X", int(rand(4294967296));
   print "SHA256:$salt:" . Digest::SHA::sha256_base64("$salt:$ENV{USER}:$ENV{PASS}")')
[ -n "$hash" ] || exit 1

cat >> "$cfg" <<EOF
define allowedWEB allowed
attr allowedWEB basicAuth $hash
attr allowedWEB validFor WEB
EOF

# FHEM runs as the fhem user; sed/cat ran as root.
chown "${FHEM_UID:-6061}:${FHEM_GID:-6061}" "$cfg"
chmod 640 "$cfg"
