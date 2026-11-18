# ADR-0009: Запуск, трасса и очистка Tier A лаборатории

Статус: принято для S3 после утверждения `docs/spec/threat-model-labs.md`.

## Контекст

Tier A должен работать на отдельном hostname без cookie платформы, получать конфигурацию сессии без oracle, писать доказуемую server-side trace и удалять состояние даже при падении worker. В S3 реализуются пять дефектов; нормативный выбор 6 из 15 становится возможен только после S6 (`ASSUMPTION(Q-21)`).

## Решение

1. Локальная точка входа использует один порт и host routing: `app.localhost` для платформы, `lab.localhost` для Shop Lab. Платформенная cookie host-only, без `Domain`.
2. Платформа выдаёт короткоживущий одноразовый launch token и передаёт его cross-origin POST body. Lab-host обменивает его server-to-server на отдельный lab access token и выставляет host-only `HttpOnly` cookie.
3. Launch/access tokens хранятся в API только как keyed digest. Повтор launch token и доступ к чужой сессии отклоняются одинаково.
4. Browser взаимодействует только с lab-host. Lab-host подписывает trace HMAC-SHA256 над детерминированным JSON: protocol version, session, sequence, kind, timestamp, nonce и payload. API проверяет подпись constant-time, session binding и строго следующий `seq`.
5. HMAC secret существует только в server-side окружениях API и lab-host. Ответы кандидату не содержат canonical defect ID, behavior key, oracle или правил сопоставления.
6. Завершение/expiry создаёт cleanup request через transactional outbox. Cleanup идемпотентен; periodic reconciler повторяет просроченный запрос и пишет технический alert. Lab-host дополнительно не обслуживает state после TTL.
7. В S3 seed выбирает 3 из 5 реализованных дефектов и их параметры. В S6 алгоритм версионируется до 6 из 15; старые template versions сохраняют прежнюю воспроизводимость.

## Последствия

- Порты не используются как граница cookie; CORS и host-only cookie проверяются браузерным тестом.
- Lab-host знает только непрозрачные behavior keys текущей сессии, но не oracle и не `LD-*`.
- Сбой worker не отменяет terminal transition; cleanup достигается повтором и независимо наблюдается.
- Смена алгоритма выбора дефектов требует новой immutable template version.

## Альтернативы

- Query-параметр для launch token отклонён: попадает в историю, referrer и access logs.
- Подпись trace в браузере отклонена: ключ пришлось бы раскрыть клиенту.
- Общий hostname на разных портах отклонён: cookie не изолируются портом.
- Активация шестого не реализованного дефекта отклонена: нарушает воспроизводимость и критерии S3.
