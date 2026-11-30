#!/usr/bin/env bash
set -euo pipefail
umask 077

: "${BACKUP_DIRECTORY:?Configure a private backup directory}"
: "${BACKUP_RECIPIENT:?Configure the verified GPG recipient fingerprint}"
: "${PGDATABASE:?Configure the PostgreSQL database}"
[[ "$BACKUP_RECIPIENT" =~ ^[0-9A-Fa-f]{40}$ || "$BACKUP_RECIPIENT" =~ ^[0-9A-Fa-f]{64}$ ]] || {
  printf 'BACKUP_RECIPIENT must be a complete GPG fingerprint.\n' >&2
  exit 1
}

exec 9>"$BACKUP_DIRECTORY/.backup.lock"
flock -n 9

timestamp=$(date -u +%Y%m%dT%H%M%SZ)
staging=$(mktemp -d "$BACKUP_DIRECTORY/.pending-$timestamp-XXXXXXXX")
trap 'rm -rf -- "$staging"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

pg_dump --format=custom --no-owner --no-privileges --no-password |
  gpg --batch --trust-model always --recipient "$BACKUP_RECIPIENT" \
    --encrypt --output "$staging/database.dump.gpg"

(
  cd "$staging"
  sha256sum database.dump.gpg > SHA256SUMS
)
bundle="$BACKUP_DIRECTORY/${staging##*/.pending-}"
mv -T -- "$staging" "$bundle"
printf 'Published PostgreSQL backup %s\n' "${bundle##*/}"
