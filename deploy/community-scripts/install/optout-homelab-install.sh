#!/usr/bin/env bash

# Copyright (c) 2021-2026 community-scripts ORG
# Author: onepulp
# License: MIT | https://github.com/community-scripts/ProxmoxVE/raw/main/LICENSE
# Source: https://github.com/onepulp/optout-homelab

source /dev/stdin <<<"$FUNCTIONS_FILE_PATH"
color
verb_ip6
catch_errors
setting_up_container
network_check
update_os

msg_info "Installing Dependencies"
$STD apt-get install -y \
  git \
  python3 \
  python3-venv \
  python3-pip
msg_ok "Installed Dependencies"

msg_info "Installing optout-homelab"
$STD git clone --recurse-submodules https://github.com/onepulp/optout-homelab.git /opt/optout-homelab
cd /opt/optout-homelab || exit
$STD python3 -m venv .venv
$STD /opt/optout-homelab/.venv/bin/pip install --upgrade pip
$STD /opt/optout-homelab/.venv/bin/pip install -r requirements.txt
mkdir -p /opt/optout-homelab/data
cp -n /opt/optout-homelab/.env.example /opt/optout-homelab/.env
RELEASE=$(get_latest_github_release "onepulp/optout-homelab")
echo "${RELEASE}" >~/.optout-homelab
msg_ok "Installed optout-homelab"

msg_info "Creating Services"
sed -i 's|/opt/fuck-db|/opt/optout-homelab|g' /opt/optout-homelab/deploy/fdb-dashboard.service /opt/optout-homelab/deploy/fdb-runner.service
cp /opt/optout-homelab/deploy/fdb-dashboard.service /etc/systemd/system/
cp /opt/optout-homelab/deploy/fdb-runner.service /etc/systemd/system/
cp /opt/optout-homelab/deploy/fdb-runner.timer /etc/systemd/system/
systemctl enable -q --now fdb-dashboard.service fdb-runner.timer
msg_ok "Created Services"

motd_ssh
customize

msg_info "Cleaning up"
$STD apt-get -y autoremove
$STD apt-get -y autoclean
msg_ok "Cleaned up"
