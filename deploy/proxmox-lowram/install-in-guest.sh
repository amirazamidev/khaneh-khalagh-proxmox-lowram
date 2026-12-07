#!/usr/bin/env bash
# ONLY for a Debian/Ubuntu GUEST VM or LXC, NOT the Proxmox host.
# Installs a single-process service bound to localhost; it does not change MikroTik or install a public proxy.
set -euo pipefail
DEPLOY_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SOURCE_DIR="$(cd "$DEPLOY_DIR/../.." && pwd)"
if [[ ${EUID} -ne 0 ]]; then echo 'Run as root inside the Linux guest: sudo bash install.sh'; exit 1; fi
if command -v pveversion >/dev/null 2>&1 || [[ -d /etc/pve ]]; then echo 'STOP: Do not run installer on Proxmox HOST.'; exit 2; fi
. /etc/os-release
if [[ "$ID" != debian && "$ID" != ubuntu && " ${ID_LIKE:-} " != *' debian '* ]]; then echo 'Only Debian/Ubuntu guests are supported by this installer.'; exit 3; fi
if [[ ! -f "$SOURCE_DIR/app.py" || ! -f "$SOURCE_DIR/requirements.txt" || ! -f "$SOURCE_DIR/static/index.html" ]]; then echo 'Missing application source files.'; exit 4; fi
if [[ ! -d /run/systemd/system ]]; then echo 'The guest must be booted with systemd.'; exit 4; fi
if [[ $(getconf LONG_BIT) != 64 ]]; then echo 'A 64-bit Linux guest is required.'; exit 4; fi
exec 9>/run/lock/khaneh-khalagh-install.lock
if ! flock -n 9; then echo 'Another installation is already running.' >&2; exit 9; fi
available=$(awk '/MemAvailable:/{print $2}' /proc/meminfo)
if [[ -r /sys/fs/cgroup/memory.max && -r /sys/fs/cgroup/memory.current ]]; then
  lim=$(cat /sys/fs/cgroup/memory.max); used=$(cat /sys/fs/cgroup/memory.current)
  if [[ $lim != max && $lim =~ ^[0-9]+$ ]]; then
    cgroup_available_kb=$(((lim-used)/1024))
    (( cgroup_available_kb < available )) && available=$cgroup_available_kb
  fi
fi
if (( available < 250 * 1024 )); then echo 'Less than 250 MiB free RAM in guest. Stop and free guest memory before installation.'; exit 5; fi
if (( $(df -Pk / | awk 'NR==2{print $4}') < 1048576 )); then echo 'Less than 1 GiB free disk space in guest. Stop and free disk space.'; exit 6; fi
if command -v ss >/dev/null 2>&1 && [[ -n $(ss -H -ltn 'sport = :8000') ]]; then
  if ! systemctl is-active --quiet khaneh-khalagh.service; then
    echo 'TCP 8000 is occupied by a different service; installer refuses to overwrite it.'; exit 7
  fi
fi
printf '\nInstalling compact Python runtime for Khaneh Khalagh inside guest...\n'
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y --no-install-recommends python3 python3-venv python3-pip ca-certificates curl iproute2
python3 -c 'import sys; assert sys.version_info >= (3,10), "Python >=3.10 is required; use Debian 12/13 or Ubuntu 22.04+ guest"'
if [[ -n $(ss -H -ltn 'sport = :8000') ]] && ! systemctl is-active --quiet khaneh-khalagh.service; then
  echo 'TCP 8000 is occupied by a different service.'; exit 7
fi
if ! id khaneh >/dev/null 2>&1; then useradd --system --home /var/lib/khaneh-khalagh --shell /usr/sbin/nologin khaneh; fi
install -d -o root -g root -m 755 /opt/khaneh-khalagh
install -d -o khaneh -g khaneh -m 750 /var/lib/khaneh-khalagh
install -d -o root -g root -m 700 /etc/khaneh-khalagh
if [[ ! -e /etc/khaneh-khalagh/khaneh.env ]]; then
  SECRET_KEY="$(python3 -c 'import secrets;print(secrets.token_urlsafe(48))')"
  RADIUS_BRIDGE_SECRET="$(python3 -c 'import secrets;print(secrets.token_urlsafe(48))')"
  (umask 077; cat > /etc/khaneh-khalagh/khaneh.env) <<ENV
DB_PATH=/var/lib/khaneh-khalagh/khaneh.db
DEMO_MODE=0
COOKIE_SECURE=1
SECRET_KEY=$SECRET_KEY
RADIUS_BRIDGE_SECRET=$RADIUS_BRIDGE_SECRET
ENV
  echo 'New application secrets created. Existing secrets are never overwritten.'
else
  echo 'Preserving existing secrets, database and accounts.'
fi
if [[ ! -x /opt/khaneh-khalagh/.venv/bin/python ]]; then python3 -m venv /opt/khaneh-khalagh/.venv; fi
/opt/khaneh-khalagh/.venv/bin/python -m pip install --no-cache-dir -r "$SOURCE_DIR/requirements.txt"
install -m 644 "$SOURCE_DIR/app.py" "$SOURCE_DIR/requirements.txt" /opt/khaneh-khalagh/
install -d -m 755 /opt/khaneh-khalagh/static
cp -a "$SOURCE_DIR/static/." /opt/khaneh-khalagh/static/
install -m 700 "$DEPLOY_DIR/backup-db.sh" /usr/local/sbin/khaneh-backup-db
install -m 700 "$DEPLOY_DIR/create-admin.sh" /usr/local/sbin/khaneh-create-admin
install -m 644 "$DEPLOY_DIR"/khaneh-backup.{service,timer} /etc/systemd/system/
install -m 644 "$DEPLOY_DIR/khaneh-khalagh.service" /etc/systemd/system/khaneh-khalagh.service
systemctl daemon-reload
systemctl enable khaneh-khalagh.service
systemctl restart khaneh-khalagh.service
for (( attempt=1; attempt<=10; attempt++ )); do
  if systemctl is-active --quiet khaneh-khalagh.service &&
     curl -fs --max-time 2 http://127.0.0.1:8000/api/health; then
    printf '\nApplication is running on 127.0.0.1:8000 inside the guest.\n'
    echo 'Create the first admin: sudo /usr/local/sbin/khaneh-create-admin'
    echo 'Set up the HTTPS reverse proxy before opening the portal to users.'
    exit 0
  fi
  sleep 1
done
echo 'Health check failed. Inspect: journalctl -u khaneh-khalagh -n 100 --no-pager' >&2
exit 8
