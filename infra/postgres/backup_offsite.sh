#!/usr/bin/env bash
set -euo pipefail
umask 077

: "${BACKUP_REMOTE:?Configure an existing rclone remote and bucket}"
max_age_hours=${BACKUP_MAX_AGE_HOURS:-24}
[[ "$max_age_hours" =~ ^[1-9][0-9]{0,3}$ ]] || {
  printf 'BACKUP_MAX_AGE_HOURS must be a positive number of hours.\n' >&2
  exit 1
}
remote=${BACKUP_REMOTE%/}
bundle_pattern='^[0-9]{8}T[0-9]{6}Z-[A-Za-z0-9]{8}$'

list_published() {
  rclone lsf --recursive --files-only --include '*/SHA256SUMS' "$remote"
}

publish() {
  : "${BACKUP_DIRECTORY:?Configure a private backup directory}"
  [[ -d "$BACKUP_DIRECTORY" ]] || {
    printf 'Backup directory does not exist: %s\n' "$BACKUP_DIRECTORY" >&2
    return 1
  }
  local archive name destination remote_files
  remote_files=$(rclone lsf --recursive --files-only \
    --include '*/SHA256SUMS' --include '*/database.dump.gpg' "$remote")
  shopt -s nullglob
  for archive in "$BACKUP_DIRECTORY"/*/; do
    name=${archive%/}
    name=${name##*/}
    [[ "$name" =~ $bundle_pattern ]] || continue
    if grep -Fxq -- "$name/SHA256SUMS" <<<"$remote_files"; then
      continue
    fi

    (cd "$archive" && sha256sum --check --status SHA256SUMS)
    destination="$remote/$name"
    if ! grep -Fxq -- "$name/database.dump.gpg" <<<"$remote_files"; then
      rclone copyto --immutable --checksum "$archive/database.dump.gpg" "$destination/database.dump.gpg"
    fi
    if ! rclone cat "$destination/database.dump.gpg" | cmp -s "$archive/database.dump.gpg" -; then
      printf 'Could not verify offsite ciphertext for %s.\n' "$name" >&2
      return 1
    fi
    rclone copyto --immutable --checksum "$archive/SHA256SUMS" "$destination/SHA256SUMS"
    printf 'Published offsite PostgreSQL backup %s\n' "$name"
  done
}

check_freshness() {
  local published entry name timestamp epoch newest=0 now
  published=$(list_published)
  while IFS= read -r entry; do
    name=${entry%/SHA256SUMS}
    [[ "$name" =~ $bundle_pattern ]] || continue
    timestamp=${name%%-*}
    epoch=$(date -u -d "${timestamp:0:4}-${timestamp:4:2}-${timestamp:6:2} ${timestamp:9:2}:${timestamp:11:2}:${timestamp:13:2}" +%s) || continue
    if (( epoch > newest )); then newest=$epoch; fi
  done <<<"$published"

  now=$(date -u +%s)
  if (( newest == 0 || newest > now || now - newest > max_age_hours * 3600 )); then
    printf 'No completed offsite PostgreSQL backup within %s hours.\n' "$max_age_hours" >&2
    return 1
  fi
  printf 'Newest completed offsite PostgreSQL backup is %s seconds old.\n' "$((now - newest))"
}

case "${1:-}" in
  sync) publish; check_freshness ;;
  check) check_freshness ;;
  *) printf 'Usage: %s {sync|check}\n' "$0" >&2; exit 2 ;;
esac
