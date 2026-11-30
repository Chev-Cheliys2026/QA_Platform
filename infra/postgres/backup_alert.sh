#!/usr/bin/env bash
set -euo pipefail

case "${1:-}" in
  qa-uz-db-backup.service|qa-uz-db-backup-offsite.service) unit=$1 ;;
  *) printf 'Unknown backup service.\n' >&2; exit 2 ;;
esac

: "${CREDENTIALS_DIRECTORY:?Missing systemd credentials directory}"
if ! status=$(printf '{"event":"postgres_backup_failed","unit":"%s"}' "$unit" |
  curl --disable --config "$CREDENTIALS_DIRECTORY/webhook.conf" \
    --proto '=https' --no-location --silent --connect-timeout 5 --max-time 15 \
    --output /dev/null --write-out '%{http_code}' \
    --header 'Content-Type: application/json' --data-binary @- 2>/dev/null); then
  printf 'Backup failure webhook transport failed for %s.\n' "$unit" >&2
  exit 1
fi
if [[ ! "$status" =~ ^2[0-9]{2}$ ]]; then
  printf 'Backup failure webhook was not accepted for %s.\n' "$unit" >&2
  exit 1
fi
printf 'Backup failure webhook delivered for %s.\n' "$unit"
