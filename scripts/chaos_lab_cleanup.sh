#!/usr/bin/env sh
set -eu

docker compose stop worker beat >/dev/null
cleanup_id=""
restore() {
  docker compose rm -sf worker-chaos >/dev/null 2>&1 || true
  docker compose start worker beat >/dev/null 2>&1 || true
}
trap restore EXIT INT TERM

cleanup_id=$(docker compose exec -T api python manage.py lab_cleanup_chaos prepare)
docker compose --profile chaos up -d worker-chaos >/dev/null
docker compose exec -T api python manage.py lab_cleanup_chaos dispatch --cleanup-id "$cleanup_id" >/dev/null
sleep 3
docker compose kill worker-chaos >/dev/null
docker compose exec -T api python manage.py lab_cleanup_chaos reconcile --cleanup-id "$cleanup_id" >/dev/null
docker compose start worker >/dev/null
docker compose exec -T api python manage.py lab_cleanup_chaos dispatch --cleanup-id "$cleanup_id" >/dev/null

attempt=0
while [ "$attempt" -lt 30 ]; do
  if docker compose exec -T api python manage.py lab_cleanup_chaos verify --cleanup-id "$cleanup_id" 2>/dev/null; then
    exit 0
  fi
  attempt=$((attempt + 1))
  sleep 1
done
echo "cleanup did not converge" >&2
exit 1
