# G2 — ручное ревью изоляции лабораторий

Автоматические проверки подтверждают локальную модель `app.localhost` / `lab.localhost`, но не заменяют ручной security gate. Все данные и пользователи в сценарии — demo.

## Граница origin и cookie

- [ ] `qa_uz_session` создаётся без `Domain`, имеет `HttpOnly`, ожидаемые `SameSite`/`Secure` для окружения и виден только `app.localhost`.
- [ ] Запросы к `lab.localhost`, включая первый `POST /launch`, не содержат `qa_uz_session`; lab cookie имеет отдельное имя и host-only scope.
- [ ] Credentialed `fetch` с lab-host к platform API блокируется браузером; API не возвращает `Access-Control-Allow-Origin` или credentials для lab origin.
- [ ] CSP, frame policy, cache headers и redirect обратно на платформу не создают обход границы origin.

## Токены и эталон

- [ ] Launch token имеет короткий TTL, одноразовый, хранится только как digest и не попадает в URL, логи, exception output или browser storage.
- [ ] Runtime access token хранится в host-only HttpOnly lab cookie; в API остаётся только digest, после очистки digest удалён.
- [ ] Бандл lab-host, source maps, OpenAPI и каждый lab API response не содержат кодов/идентификаторов дефектов, ожидаемого поведения, правил сопоставления или remediation.
- [ ] HMAC trace принимается только для выбранного поведения текущей сессии; replay, перестановка sequence, чужая сессия и клиентская подпись отклоняются.

## Жизненный цикл и очистка

- [ ] Квота, TTL, reset limit и ownership проверяются сервером; чужой пользователь получает concealment response.
- [ ] Finish и expiry создают идемпотентную cleanup request; повторная обработка не возвращает уничтоженное состояние.
- [ ] При реальном убийстве worker во время cleanup reconciler повторяет операцию, удаляет runtime и access-token digest, переводит сессию в `destroyed` и создаёт `lab_cleanup_deadline_missed` alert.
- [ ] При недоступности runtime cleanup остаётся повторяемой, ошибка не раскрывает токены или oracle и видна оператору.

## Ручное воспроизведение пяти дефектов

- [ ] На фиксированных demo seed воспроизводятся LD-01, LD-02, LD-04, LD-06 и LD-09; каждый даёт trace только после фактического триггера.
- [ ] Reset возвращает чистое состояние, сохраняя immutable историю reset/trace в control plane.
- [ ] Ни один экран не показывает пользователю, какой дефект выбран; тексты доступны на uz/ru/en и не содержат непереведённых строк.

## Команды и подпись

1. `docker compose up --build --wait`
2. `docker compose --profile checks run --build --rm lab-e2e`
3. `python scripts/scan_lab_leaks.py`
4. В WSL2: `sh scripts/chaos_lab_cleanup.sh`

Gate G2 считается пройденным только после отметок, просмотра логов gateway/API/worker/shop-lab на отсутствие секретов и подписи назначенного security reviewer.
