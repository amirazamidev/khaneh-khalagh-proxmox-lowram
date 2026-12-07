#!/usr/bin/env bash
# Checks only; safe to run on a Linux guest. Never changes server state.
set -euo pipefail
printf '\n=== Khaneh Khalagh / Proxmox guest preflight ===\n'
if command -v pveversion >/dev/null 2>&1 || [ -d /etc/pve ]; then
  echo 'STOP: This appears to be the Proxmox HOST. Install the application inside a suitable VM or LXC guest.'
  exit 2
fi
[ -r /etc/os-release ] && . /etc/os-release && printf 'OS: %s\n' "${PRETTY_NAME:-unknown}"
printf 'Architecture: %s\n' "$(uname -m)"
printf 'CPU cores visible: %s\n' "$(getconf _NPROCESSORS_ONLN)"
awk '/MemTotal:/{total=$2}/MemAvailable:/{avail=$2}END{printf "Guest RAM total: %.0f MiB | available: %.0f MiB\n", total/1024, avail/1024; if(avail < 450*1024) print "WARNING: less than 450 MiB available; review existing processes before installing."}' /proc/meminfo
if [[ -r /sys/fs/cgroup/memory.max && -r /sys/fs/cgroup/memory.current ]]; then
  lim=$(cat /sys/fs/cgroup/memory.max); used=$(cat /sys/fs/cgroup/memory.current)
  if [[ $lim != max && $lim =~ ^[0-9]+$ ]]; then printf 'Cgroup limit: %d MiB | remaining: %d MiB\n' "$((lim/1048576))" "$(((lim-used)/1048576))"; fi
fi
printf 'Disk filesystem: '; df -h / | tail -1
if command -v ss >/dev/null 2>&1; then
  printf '\nTCP listeners on ports 80, 443, 8000:\n'
  ss -ltn | awk 'NR==1 || $4 ~ /:(80|443|8000)$/'
fi
if command -v python3 >/dev/null 2>&1; then python3 --version; else echo 'Python 3 absent; installer can install it via apt'; fi
printf '\nInfo: 1 vCPU and 512 MiB to 1 GiB total guest RAM are starting targets for a small pilot.\n'
printf '=== Preflight complete (no changes) ===\n'
