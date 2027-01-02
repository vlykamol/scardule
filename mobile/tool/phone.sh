#!/bin/bash
# Saves the app's progress off the iPhone, puts it back, or reinstalls the app.
#
#   tool/phone.sh backup            copy workouts and settings to this Mac
#   tool/phone.sh restore [folder]  put the latest backup (or that one) back on the phone
#   tool/phone.sh reinstall         back up, then build and install again
#
# Backups go to ~/Scardule-backups, or to $SCARDULE_BACKUPS, which may be a folder that
# Google Drive or iCloud Drive keeps in step. They are personal: never put them in the repo.
# $SCARDULE_PHONE names the phone if more than one is connected.
set -euo pipefail

app=com.vlykamol.scardule
backups="${SCARDULE_BACKUPS:-$HOME/Scardule-backups}"
files=(history.json app_lock.json routines.json settings.json)
cd "$(dirname "$0")/.."

phone="${SCARDULE_PHONE:-}"
if [ -z "$phone" ]; then
  list=$(mktemp)
  xcrun devicectl list devices --json-output "$list" >/dev/null
  phone=$(python3 -I -c '
import json, sys
phones = [d["hardwareProperties"]["udid"] for d in json.load(open(sys.argv[1]))["result"]["devices"]
          if d["hardwareProperties"].get("deviceType") == "iPhone"
          and d["connectionProperties"].get("pairingState") == "paired"]
print(phones[0] if len(phones) == 1 else "")' "$list")
  rm -f "$list"
  [ -n "$phone" ] || { echo "Connect one iPhone, or set SCARDULE_PHONE." >&2; exit 1; }
fi

copy() { # from|to, source, destination
  xcrun devicectl device copy "$1" --device "$phone" --timeout 60 --domain-type appDataContainer \
    --domain-identifier "$app" --source "$2" --destination "$3" >/dev/null 2>&1
}

backup() {
  local to="$backups/$(date +%Y-%m-%d_%H%M%S)" got=0
  mkdir -p "$to"
  for file in "${files[@]}"; do
    if copy from "Documents/$file" "$to/$file"; then got=1; echo "Saved $file"; fi
  done
  if [ "$got" = 0 ]; then
    rmdir "$to"
    echo "Nothing was copied. Unlock the phone and check the app is installed." >&2
    return 1
  fi
  echo "Backup is in $to"
}

restore() {
  local from="${1:-}"
  [ -n "$from" ] || from=$(ls -d "$backups"/*/ 2>/dev/null | tail -1)
  [ -n "$from" ] || { echo "No backup in $backups" >&2; return 1; }
  for file in "${files[@]}"; do
    [ -f "${from%/}/$file" ] || continue
    copy to "${from%/}/$file" "Documents/$file" || { echo "Could not restore $file" >&2; return 1; }
    echo "Restored $file"
  done
  # The app reads these when it starts.
  xcrun devicectl device process launch --device "$phone" --terminate-existing "$app" >/dev/null 2>&1 ||
    echo "Close Scardule fully and open it again."
}

case "${1:-}" in
  backup) backup ;;
  restore) restore "${2:-}" ;;
  reinstall)
    # A first install has nothing to save.
    backup || echo "Carrying on without a backup."
    # Installing over the app keeps its data. Deleting the app is what loses it.
    flutter="$HOME/fvm/versions/3.50.2/bin/flutter"
    [ -x "$flutter" ] || flutter=flutter
    "$flutter" run --release --no-resident -d "$phone"
    ;;
  *) sed -n '2,11p' "$0"; exit 1 ;;
esac
