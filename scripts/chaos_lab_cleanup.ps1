$ErrorActionPreference = "Stop"

docker compose stop worker beat | Out-Null
try {
    $cleanupId = docker compose exec -T api python manage.py lab_cleanup_chaos prepare
    $cleanupId = $cleanupId.Trim()
    docker compose --profile chaos up -d worker-chaos | Out-Null
    docker compose exec -T api python manage.py lab_cleanup_chaos dispatch --cleanup-id $cleanupId | Out-Null
    Start-Sleep -Seconds 3
    docker compose kill worker-chaos | Out-Null
    docker compose exec -T api python manage.py lab_cleanup_chaos reconcile --cleanup-id $cleanupId | Out-Null
    docker compose start worker | Out-Null
    docker compose exec -T api python manage.py lab_cleanup_chaos dispatch --cleanup-id $cleanupId | Out-Null
    $deadline = (Get-Date).AddSeconds(30)
    do {
        Start-Sleep -Seconds 1
        docker compose exec -T api python manage.py lab_cleanup_chaos verify --cleanup-id $cleanupId 2>$null
        if ($LASTEXITCODE -eq 0) { break }
    } while ((Get-Date) -lt $deadline)
    if ($LASTEXITCODE -ne 0) { throw "cleanup did not converge" }
}
finally {
    docker compose rm -sf worker-chaos | Out-Null
    docker compose start worker beat | Out-Null
}
