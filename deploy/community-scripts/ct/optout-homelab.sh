#!/usr/bin/env bash
_cs_boot="${COMMUNITY_SCRIPTS_CORE_DIR:-$(dirname "${BASH_SOURCE[0]}")/../../core}/core/build.func"
source "$_cs_boot" 2>/dev/null || source <(curl -fsSL "${COMMUNITY_SCRIPTS_CORE_URL:-https://raw.githubusercontent.com/community-scripts/core/main}/core/build.func")
# Copyright (c) 2021-2026 community-scripts ORG
# Author: onepulp
# License: MIT | https://github.com/community-scripts/ProxmoxVE/raw/main/LICENSE
# Source: https://github.com/onepulp/optout-homelab

APP="optout-homelab"
var_tags="${var_tags:-privacy;automation}"
var_cpu="${var_cpu:-1}"
var_ram="${var_ram:-512}"
var_disk="${var_disk:-4}"
var_os="${var_os:-debian}"
var_version="${var_version:-12}"
var_unprivileged="${var_unprivileged:-1}"

header_info "$APP"
variables
color
catch_errors

function update_script() {
  header_info
  check_container_storage
  check_container_resources

  if [[ ! -d /opt/optout-homelab ]]; then
    msg_error "No ${APP} Installation Found!"
    exit
  fi

  RELEASE=$(get_latest_github_release "onepulp/optout-homelab")
  if check_for_gh_release "optout-homelab" "onepulp/optout-homelab"; then
    msg_info "Stopping Services"
    systemctl stop fdb-dashboard.service fdb-runner.timer
    msg_ok "Stopped Services"

    msg_info "Updating ${APP} to ${RELEASE}"
    cd /opt/optout-homelab || exit
    $STD git pull --ff-only
    $STD git submodule update --init --recursive
    $STD /opt/optout-homelab/.venv/bin/pip install -r requirements.txt
    echo "${RELEASE}" >~/.optout-homelab
    msg_ok "Updated ${APP} to ${RELEASE}"

    msg_info "Starting Services"
    systemctl start fdb-dashboard.service fdb-runner.timer
    msg_ok "Started Services"
    msg_ok "Updated successfully!"
  fi
  exit
}

start
build_container
description

msg_ok "Completed successfully!\n"
echo -e "${CREATING}${GN}${APP} setup has been successfully initialized!${CL}"
echo -e "${INFO}${YW} Access it using the following URL:${CL}"
echo -e "${TAB}${GATEWAY}${BGN}http://${IP}:8080/setup${CL}"
