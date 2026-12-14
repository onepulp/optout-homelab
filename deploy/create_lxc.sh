#!/usr/bin/env bash
set -euo pipefail

# One-line Proxmox VE LXC creator for optout-homelab
# Run on the Proxmox host shell:
#   bash -c "$(curl -fsSL https://raw.githubusercontent.com/onepulp/optout-homelab/main/deploy/create_lxc.sh)"

CTID="${CTID:-$(pvesh get /cluster/nextid)}"
HOSTNAME="${HOSTNAME:-optout-homelab}"
STORAGE="${STORAGE:-local-lvm}"
TEMPLATE_STORAGE="${TEMPLATE_STORAGE:-local}"
BRIDGE="${BRIDGE:-vmbr0}"
CORES="${CORES:-1}"
MEMORY="${MEMORY:-1024}"
DISK_GB="${DISK_GB:-8}"

echo "Creating LXC $CTID ($HOSTNAME)..."
pveam update >/dev/null
TEMPLATE=$(pveam available --section system | awk '/debian-12-standard/ {print $2}' | sort -V | tail -n1)
if [ -z "$TEMPLATE" ]; then
  echo "Could not find a Debian 12 template." >&2
  exit 1
fi

if ! pveam list "$TEMPLATE_STORAGE" | grep -q "$TEMPLATE"; then
  echo "Downloading $TEMPLATE..."
  pveam download "$TEMPLATE_STORAGE" "$TEMPLATE"
fi

pct create "$CTID" "${TEMPLATE_STORAGE}:vztmpl/${TEMPLATE}" \
  --hostname "$HOSTNAME" \
  --cores "$CORES" \
  --memory "$MEMORY" \
  --swap 512 \
  --rootfs "${STORAGE}:${DISK_GB}" \
  --net0 "name=eth0,bridge=${BRIDGE},ip=dhcp" \
  --unprivileged 1 \
  --features nesting=1 \
  --onboot 1

pct start "$CTID"
echo "Waiting for container networking..."
sleep 6

pct exec "$CTID" -- apt-get update
pct exec "$CTID" -- apt-get install -y git curl
pct exec "$CTID" -- git clone --recurse-submodules https://github.com/onepulp/optout-homelab.git /opt/fuck-db
pct exec "$CTID" -- bash /opt/fuck-db/deploy/setup_lxc.sh

IP=$(pct exec "$CTID" -- hostname -I | awk '{print $1}')
echo ""
echo "optout-homelab is ready!"
echo "Open http://${IP}:8080/setup in your browser to configure your profile, email App Password, and AI settings."
