#!/usr/bin/env bash
set -euo pipefail
if [[ $EUID -ne 0 ]]; then echo 'Run as root inside guest.'; exit 1; fi
if [[ ! -f /etc/khaneh-khalagh/khaneh.env ]]; then echo 'Install the service first.'; exit 2; fi
set -a
# The file is generated with URL-safe secrets; do not edit it with arbitrary shell commands.
. /etc/khaneh-khalagh/khaneh.env
set +a
cd /opt/khaneh-khalagh
runuser -u khaneh -- env DB_PATH="$DB_PATH" SECRET_KEY="$SECRET_KEY" DEMO_MODE=0 /opt/khaneh-khalagh/.venv/bin/python app.py --create-admin
