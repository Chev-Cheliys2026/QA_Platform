# Threat model лабораторий Tier A

Статус: проект для утверждения владельцем перед кодом S3. Покрывает LAB-001..005 и LAB-008..011. Реализация S3 запрещена до явного утверждения этого документа.

## 1. Область и цели защиты

В области S3 находятся control plane лабораторий, Shop Lab Tier A, запуск по одноразовому токену, состояние сессии, серверная трасса, TTL/квоты/сброс/завершение и очистка. Первые намеренные дефекты: LD-01, LD-02, LD-04, LD-06 и LD-09.

Главные цели:

1. Кандидат не получает эталон, канонические ID дефектов, ожидаемое поведение и правила сопоставления до разрешённого этапа.
2. Платформенная сессия не пересекает границу lab-host; lab-host не получает CORS-доступ к API платформы.
3. Трассу нельзя создать или изменить из браузера без серверной подписи lab-host.
4. Пользователь не читает, не изменяет и не завершает чужую lab session.
5. Состояние Tier A уничтожается после TTL или terminal transition даже при падении worker; просрочка очистки наблюдаема.

Вне области S3: отправки и оценка, reviewer assignment, evidence, Tier B и исполнение пользовательского кода. Угроза подмены ревьюера сохраняется в таблице, но её контроль и тест выполняются в S4.

## 2. Активы и нарушители

| Актив | Нарушитель | Недопустимый результат |
|---|---|---|
| Oracle: `oracle_id`, expected state, trigger signature, matching/grading rules, remediation | Кандидат, бот | Получение через JS, HTML, source map, API, ошибки, trace или логи |
| Seed, параметры и состояние lab session | Другой кандидат | IDOR, угадывание, повтор launch token, изменение чужого состояния |
| Платформенная cookie-сессия | lab-host, скомпрометированный lab UI | Получение cookie или выполнение credentialed API-запросов |
| Trace и её порядок | Кандидат, replay-клиент | Подделка события, перестановка `seq`, повтор или привязка к другой сессии |
| Ресурсы lab-host и control plane | Кандидат, бот | Обход квот, бесконечные сессии/сбросы, использование как прокси |
| Состояние завершённой/просроченной сессии | Сбой worker | Сохранение данных после cleanup deadline без алерта |
| Ключ HMAC и signing material | Браузер, логи, репозиторий | Подписание клиентом или повторное использование между окружениями |

Все данные S3 демонстрационные. Реальные платёжные, адресные и пользовательские данные в Shop Lab запрещены.

## 3. Границы доверия и потоки

```text
Browser
  ├─ app.localhost  ── host-only platform cookie ──► Web/API control plane
  │                              │
  │                              └─ одноразовый launch token в POST body
  └─ lab.localhost  ── host-only lab cookie ───────► Shop Lab server
                                                        │
                                                        ├─ allowlisted internal API
                                                        │  HMAC trace/config only
                                                        └─ isolated session state
```

- Даже локально платформа и лаборатория используют разные имена хостов: `app.localhost` и `lab.localhost`. Разные порты одного hostname не считаются изоляцией cookie.
- Cookie платформы создаётся без атрибута `Domain`, с `HttpOnly`, `SameSite=Lax`; в production также `Secure`. Она не должна присутствовать в запросах к `lab.localhost`.
- Launch token непрозрачный, одноразовый, с TTL и привязкой к lab session/владельцу. Он передаётся cross-origin form POST в body, не в query string и не в `Referer`. После обмена lab-host выдаёт отдельную host-only lab cookie.
- Browser обращается к платформенному API только через `app.localhost`. API не возвращает `Access-Control-Allow-Origin` для `lab.localhost`, не разрешает credentialed CORS и отклоняет preflight этого origin.
- Browser отправляет действия Shop Lab только lab-host. Trace подписывает server-side lab-host; HMAC key недоступен JS, HTML, image/config endpoints и логам.
- Исходящая сеть lab-host закрыта по умолчанию. Разрешён только явно заданный внутренний адрес control plane для получения конфигурации и отправки trace; произвольный URL, DNS и пользовательский proxy target запрещены.

## 4. Классификация данных на границе лаба

| Данные | Где допустимы | Где запрещены |
|---|---|---|
| Oracle и канонические ID `LD-*` | Только API/database control plane и server-side тестовые fixtures | Browser bundle, HTML, source maps, lab-host responses, public config, trace responses, логи |
| Ожидаемое поведение, `expected_state`, `trigger_signature` | Только oracle control plane | Любой ответ кандидату или lab-host bundle |
| Matching/grading policy, `matched_defect_id`, remediation | Только control plane; раскрытие по правилам S4 | Все S3 public/owner/lab-host API responses |
| Opaque behavior flags и параметры | Server-side lab-host для текущей сессии | Browser и API ответа кандидату; названия не должны кодировать `LD-*` или смысл oracle |
| Seed и template version | Owner API и server-side lab-host | Чужой пользователь, публичные ответы, логи |
| Trace events | Control plane, владелец в разрешённом сокращённом представлении | HMAC, внутренние canonical payload и чужие session IDs в браузере |

Опубликованные требования сценария («итог равен сумме позиций» и подобные) не являются скрытым oracle и остаются доступны кандидату. Запрещено раскрывать конкретный `expected_state`, привязанный к выбранному дефекту и его seed/параметрам.

Запрещённый словарь для автоматического сканера включает как минимум: `LD-01`…`LD-15`, `oracle_id`, `expected_state`, `expected_behavior`, `trigger_signature`, `grading_policy`, `matching_rule`, `matched_defect_id`, `severity_reference`, `remediation`, а также их camelCase-варианты. Сканер дополняется значениями из server-only fixture, чтобы находить не только имена полей, но и эталонные строки.

## 5. Угрозы, контроли и обязательные тесты

| ID | Угроза | Контроль | Автоматическая проверка S3 | Остаточный риск / владелец |
|---|---|---|---|---|
| TM-LAB-01 | Кража эталона из JS, HTML, source map или API | Oracle только в API; browser bundle generic; server-only fixtures; allowlist сериализаторов | Скрипт собирает lab-host, сканирует bundle/source maps и все lab API response schemas + runtime responses по запрещённому словарю; найденное слово блокирует CI | Семантический reverse engineering поведения полностью не устраняется; G2 manual review |
| TM-LAB-02 | Подделка trace-событий | HMAC над canonical body, session binding, timestamp/nonce и монотонный `seq`; ключ только server-side | Клиентская/неподписанная, неверно подписанная, replay, skipped/out-of-order и cross-session trace отклоняются | Компрометация server-side ключа требует ротации; security review |
| TM-LAB-03 | Доступ к чужой session/state | Непрозрачные UUID/token digests, owner policy на каждый endpoint, одинаковый `404` | Для GET/reset/finish/config: anonymous, foreign user и foreign token; токен хранится только digest и повторно не используется | Утечка активного lab token до обмена; ограничивается TTL/одноразовостью |
| TM-LAB-04 | Исчерпание ресурсов | Лимит активных сессий, запусков и reset; TTL; bounded payload; rate limit; idempotency start | Границы quota, параллельные старты с одним/разными keys, reset limit, oversized input, истечение TTL | Production-значения лимитов требуют tuning; владелец + ops до production |
| TM-LAB-05 | Использование lab-host как proxy | Default-deny egress, allowlist только internal control plane, URL не принимается от пользователя | Запрос к произвольному HTTP/DNS target не проходит; internal trace/config продолжает работать | Docker Desktop policy не равна production network policy; повторить G2 в staging |
| TM-LAB-06 | Cookie-утечка между origin | Разные hostnames; platform cookie host-only без `Domain`; отдельная lab cookie | Browser test: после login запрос к `lab.localhost` не содержит `qa_uz_session`; Set-Cookie платформы не содержит `Domain` | Требуется повторная проверка на production domain/TLS |
| TM-LAB-07 | CORS-доступ lab-host к platform API | Platform API не allowlist-ит `lab.localhost`, credentials запрещены | Preflight и credentialed fetch с Origin `lab.localhost` не получают разрешающих CORS headers; state-changing request не выполняется | XSS на `app` остаётся отдельной угрозой платформы |
| TM-LAB-08 | Использование старого/повторного launch token | Digest-at-rest, TTL, atomic one-time consume, session/owner binding | Replay после успешного обмена, expired/revoked token и token другой session отклоняются одинаково | Кража до первого consume ограничена коротким TTL |
| TM-LAB-09 | Неочищенное состояние при падении worker | Terminal state фиксируется транзакционно; cleanup idempotent; lab state имеет собственный TTL; periodic reconciler повторяет; stale cleanup вызывает alert event/metric | Chaos test останавливает worker после terminal transition и до подтверждения cleanup, затем запускает reconciler: state уничтожено, повтор безопасен, alert зафиксирован | Реальный канал оповещения выбирается в observability/production; S3 проверяет событие и метрику, не внешнего провайдера |
| TM-LAB-10 | Невоспроизводимый или подменённый seed | Immutable template version + seed; deterministic selection/config; server-side snapshot | Отдельный тест LD-01, LD-02, LD-04, LD-06, LD-09 воспроизводит trigger по фиксированному seed и подтверждает server trace | Остальные 10 дефектов — S6 |
| TM-LAB-11 | Подмена ревьюера или автор оценивает себя | Blind review, staff assignment, reviewer ≠ author | Отложено в S4 вместе с reviewer queue и invariant 3 | Блокирует G2/G3 S4, не кодируется в S3 |

## 6. Проект протокола trace

Подписывается canonical representation следующих полей: версия протокола, непрозрачный session reference, `seq`, тип события, timestamp, nonce и digest разрешённого payload. Подпись передаётся отдельным header. API проверяет подпись constant-time, допустимое временное окно, nonce/replay и следующий ожидаемый `seq` до записи.

Payload trace использует allowlist по типу события. Произвольные пользовательские строки, email, platform cookie, launch token, HMAC и oracle-поля не принимаются и не логируются. Запись trace append-only; повтор `(session, seq)` не создаёт второе событие.

Точный cryptographic construction и формат canonical serialization фиксируются в ADR при реализации. До ADR нельзя выбирать собственную криптографию или добавлять библиотеку.

## 7. Очистка и chaos-сценарий

1. API атомарно переводит lab session в terminal state и записывает cleanup request в outbox.
2. Worker начинает cleanup; тест останавливает его после получения задачи, но до подтверждения удаления.
3. Независимый TTL lab-host делает состояние недоступным после expiry, а periodic reconciler находит незавершённый cleanup после конфигурируемого deadline.
4. Reconciler повторяет idempotent delete, фиксирует `cleanup_succeeded` и поднимает технический alert о нарушении deadline.
5. Тест доказывает отсутствие состояния через API lab-host, наличие alert event/metric и безопасность повторного cleanup.

Тест использует сокращённые конфигурируемые интервалы и demo state; production TTL и alert channel здесь не утверждаются.

## 8. Проверки для гейта G2

До завершения S3 автоматизированы:

- сканирование bundle/source maps и полного набора lab API responses;
- origin/cookie/CORS isolation на `app.localhost` и `lab.localhost`;
- HMAC/replay/sequence/cross-session tests;
- owner/foreign/anonymous tests на каждый объектный endpoint;
- quotas, TTL, reset и idempotent start;
- default-deny egress с единственным internal allowlist;
- deterministic tests пяти дефектов по seed;
- worker-kill cleanup chaos test и alert assertion.

Финальный ручной чек-лист `G2_LAB_ISOLATION_REVIEW.md` будет подготовлен в конце S3. В нём человек отдельно проверяет DevTools cookies/network, CORS, содержимое production bundle/source maps, container network policy, отсутствие oracle в ошибках/логах и фактическое уничтожение state.

## 9. Критерии принятия threat model

Владелец подтверждает до начала кода:

1. cross-origin launch через одноразовый POST token и отдельную host-only lab cookie;
2. server-side trace: браузер не владеет HMAC key;
3. allowlisted internal egress как единственное исключение из default-deny lab-host;
4. eventual cleanup через независимый TTL + reconciler и технический alert при пропуске deadline;
5. reviewer threat отложена в S4, остальные TM-LAB-01..10 обязательны в S3.
