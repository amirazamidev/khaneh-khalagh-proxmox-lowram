#!/usr/bin/env bash
set -euo pipefail

deploy_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/deploy/proxmox-lowram" && pwd)"

usage() {
  cat <<'HELP'
Usage: sudo bash install.sh [--install | --check | --create-admin | --backup | --help]
  --install       Install or update the service inside a Debian/Ubuntu guest (default).
  --check         Report guest resources and listeners without changing the system.
  --create-admin  Interactively create an administrator after installation.
  --backup        Back up the installed SQLite database.
HELP
}

if (( $# > 1 )); then usage >&2; exit 64; fi
case "${1:---install}" in
  --install) exec bash "$deploy_dir/install-in-guest.sh" ;;
  --check) exec bash "$deploy_dir/preflight.sh" ;;
  --create-admin) exec bash "$deploy_dir/create-admin.sh" ;;
  --backup) exec bash "$deploy_dir/backup-db.sh" ;;
  -h|--help) usage ;;
  *) usage >&2; exit 64 ;;
esac
