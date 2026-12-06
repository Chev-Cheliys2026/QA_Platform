# Соглашения API

## 1. Общие
- REST/JSON, префикс `/api/v1`. OpenAPI 3.1 генерируется из кода и коммитится (`apps/api/openapi.yaml`). CI падает при расхождении.
- Идентификаторы в URL: UUID. Поля: `snake_case`. Время: ISO 8601 UTC.
- Аутентификация: cookie-сессия + CSRF-токен. Токены в заголовке только для внутренних вызовов lab-host (подпись).
- Пагинация курсорная: `?limit=&cursor=`, ответ `{items, next_cursor}`. Лимит максимум 100.
- Фильтры и сортировка явно перечислены в схеме. Произвольная сортировка по полям вне списка запрещена.
- Язык ответа: `Accept-Language` или профиль. Сообщения для пользователя по ключам, не по сырому тексту.

## 2. Ошибки (RFC 9457)
```json
{
  "type": "https://qa.uz/problems/invalid-transition",
  "title": "Invalid transition",
  "status": 409,
  "code": "invalid_transition",
  "detail": "Application cannot move from rejected to interview.",
  "errors": [{"field": "status", "code": "not_allowed"}],
  "trace_id": "..."
}
```
`code` берётся из реестра ниже. Новый код добавляется в этот файл в том же PR.

| code | HTTP | Смысл |
|---|---|---|
| `validation_failed` | 422 | Поля не прошли проверку |
| `invalid_token` | 400 | Одноразовый токен неверен, истёк, отозван или уже использован |
| `unauthenticated` | 401 | Нет сессии |
| `forbidden` | 403 | Нет прав по объекту |
| `not_found` | 404 | Нет объекта или он скрыт политикой |
| `invalid_transition` | 409 | Недопустимый переход состояния |
| `conflict` | 409 | Конфликт версии или уникальности |
| `idempotency_mismatch` | 422 | Тот же ключ с другим телом |
| `rate_limited` | 429 | Лимит исчерпан, есть `Retry-After` |
| `quota_exceeded` | 403 | Квота (сессии лаба, пересдачи) |
| `lab_locked` | 403 | Не выполнены условия открытия лаборатории |
| `booking_check_unavailable` | 503 | Учебный стенд бронирования не вернул результат |
| `session_expired` | 410 | Сессия лаба истекла |
| `gate_not_reproduced` | 422 | Дефект не воспроизведён |
| `org_not_verified` | 403 | Организация без верификации |

Права скрытых объектов возвращают `404`, а не `403`, где утечка существования опасна (профили, отправки).

## 3. Идемпотентность
POST создания сессии лаба, отправки, отклика, запроса контакта и письма-приглашения принимают `Idempotency-Key` (UUID). Ключ хранится с хэшем тела 24 часа. Повтор с тем же телом возвращает исходный ответ, с другим телом — `idempotency_mismatch`.

## 4. Конкурентность
Изменяемые ресурсы возвращают `ETag` и принимают `If-Match`. Несовпадение даёт `409 conflict`.

## 5. Ключевые эндпоинты M1 (контракт, детали в OpenAPI)

| Группа | Метод и путь |
|---|---|
| Auth | `POST /auth/register`, `/auth/verify-email`, `/auth/login`, `/auth/logout`, `/auth/password/reset`, `/auth/password/confirm` |
| Профиль | `GET/PATCH /me/profile`, `GET/PUT /me/visibility`, `GET/POST /me/visibility-grants`, `POST /me/visibility-grants/{id}/revoke`, `GET /candidates/{public_id}` |
| Навыки | `GET /skills`, `GET/POST /me/claims`, `DELETE /me/claims/{id}` |
| Согласия | `GET /legal/documents`, `POST /me/consents`, `POST /me/data-requests` |
| Лабы | `GET /labs`, `POST /labs/{id}/sessions`, `GET /lab-sessions/{id}`, `POST /lab-sessions/{id}/booking-check`, `POST /lab-sessions/{id}/reset`, `POST /lab-sessions/{id}/finish` |
| Отправки | `POST /lab-sessions/{id}/submissions`, `PATCH /submissions/{id}`, `POST /submissions/{id}/submit`, `POST /submissions/{id}/appeal` |
| Паспорт | `GET /me/passport`, `GET /candidates/{public_id}/passport`, `GET /me/opportunities`, `GET /verify/{evidence_id}` (публичный) |
| Вакансии | `GET /jobs`, `GET /jobs/{id}`, `POST /jobs/{id}/applications`, `GET /me/applications`, `POST /applications/{id}/withdraw` |
| Организация | `POST /orgs`, `POST /orgs/{id}/verification`, `POST/PATCH /orgs/{id}/jobs`, `POST /jobs/{id}/submit-for-review`, `GET /jobs/{id}/applications`, `POST /applications/{id}/transition`, `POST /candidates/{id}/contact-requests` |
| Ревью | `GET /review/queue`, `POST /review/{assignment_id}/scores`, `POST /review/{assignment_id}/finalize` |
| Staff | `GET /admin/moderation`, `POST /admin/orgs/{id}/decision`, `POST /admin/evidence/{id}/revoke`, `GET /admin/audit` |
| Внутренние | `POST /internal/lab-trace` (подпись), `GET /internal/lab-flags` (токен сессии) |

## 6. Безопасность API
- Каждый вью вызывает политику объекта. Тесты доступа обязательны (AGENTS.md §3, п.7).
- Лимиты запросов по IP и по пользователю, отдельные строгие для auth и отправки писем.
- Ответы не содержат поля эталона, внутренние идентификаторы дефектов и данные других тенантов.
- Заголовки безопасности включены глобально.
