#!/usr/bin/env bash
# Online SQLite backup uses the SQLite backup API (safe even when WAL is active).
set -euo pipefail
if [[ $EUID -ne 0 ]]; then echo 'Run as root inside guest.'; exit 1; fi
if [[ ! -f /etc/khaneh-khalagh/khaneh.env ]]; then echo 'Install the service first.'; exit 2; fi
umask 077
. /etc/khaneh-khalagh/khaneh.env
OUTDIR=/var/backups/khaneh-khalagh
install -d -m 700 "$OUTDIR"
export OUTDIR DB_PATH
python3 - <<'PY'
import os,sqlite3,datetime,pathlib
src=pathlib.Path(os.environ['DB_PATH'])
if not src.is_file(): raise SystemExit('Application database not found')
out=pathlib.Path(os.environ['OUTDIR'])/('khaneh-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%SZ')+'.sqlite3')
with sqlite3.connect(f'file:{src}?mode=ro', uri=True) as input_db:
    with sqlite3.connect(out) as backup_db:
        input_db.backup(backup_db)
out.chmod(0o600)
print('Backup:',out)
PY
find "$OUTDIR" -name 'khaneh-*.sqlite3' -mtime +14 -delete
