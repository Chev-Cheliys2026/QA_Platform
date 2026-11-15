# Доменная модель

Модель минимальна и нормализована. Типы идентификаторов: UUIDv7 для публичных ссылок, внутренний bigint допустим. Время: `timestamptz` в UTC. Все таблицы имеют `created_at`; изменяемые имеют `updated_at` и `version`.

## 1. Контексты и сущности

| Контекст | Сущности | Ключевые ограничения |
|---|---|---|
| identity | `user`, `identity` (email), `credential` (хэш пароля), `session`, `recovery_token`, `account_event` | уникальный подтверждённый email; секреты только в виде дайджеста; ротация сессий |
| consent | `legal_document`, `consent_receipt`, `consent_withdrawal`, `data_request` | неизменяемые записи: документ, версия, цель, язык |
| profiles | `candidate_profile`, `profile_visibility`, `visibility_grant`, `contact_request` | видимость по умолчанию `private`; грант ограничен по сроку и получателю |
| skills | `skill`, `skill_alias`, `skill_prerequisite`, `skill_claim`, `taxonomy_version` | уникальный slug; алиасы uz/ru/en; claim не меняет evidence |
| labs | `lab_template`, `lab_template_version`, `lab_defect`, `lab_session`, `lab_session_defect`, `lab_trace_event`, `lab_reset` | версия шаблона неизменяема после публикации; `lab_trace_event` пишет только сервер лаба |
| assessments | `rubric_version`, `submission`, `submission_version`, `assessment`, `assessment_score`, `review_assignment`, `appeal` | одна финализированная оценка на версию отправки; ревьюер ≠ автор; append-only |
| evidence | `evidence`, `evidence_revocation`, `verification_event` | выдаётся только из оценки с вердиктом `pass`; не обновляется, только отзывается |
| orgs | `organization`, `org_membership`, `org_invitation`, `org_verification` | уникальное активное членство; граница тенанта |
| jobs | `job`, `job_version`, `job_skill`, `application`, `application_event` | один активный отклик на пару пользователь+вакансия; допустимые переходы статусов |
| matching | `coverage_snapshot` (производная, перестраиваемая) | не источник истины; пересчитывается из evidence и job_skill |
| notifications | `outbox_event`, `notification_delivery`, `notification_preference` | уникальность `(event, recipient, channel)` |
| audit | `audit_event` | только вставка; доступ через отдельную роль БД |
| platform | `feature_flag`, `config_version`, `analytics_event` | конфигурация версионируется |

## 2. Критические агрегаты

```
lab_session
  id, user_id, template_version_id, seed, state, ttl_expires_at,
  started_at, finished_at, reset_count, opaque_token_digest
lab_session_defect            -- какие дефекты и с какими параметрами выбраны сидом
  session_id, defect_id, params(jsonb), position
lab_trace_event               -- пишет сервер лаба, подписано
  session_id, seq, kind, payload(jsonb), emitted_at, signature
submission
  id, session_id, user_id, current_version_id, state
submission_version
  id, submission_id, n, payload(jsonb: title, severity, preconditions, env, steps,
  expected, actual, evidence_refs, impact, reproducibility, area), created_at
assessment
  id, submission_version_id, rubric_version_id, auto_score, final_score,
  gate_reproduced(bool), matched_defect_id, verdict, state, finalized_at
assessment_score
  assessment_id, reviewer_id|null, source(auto|reviewer|second_reviewer|appeal),
  criteria(jsonb), total, confidence, notes, created_at
evidence
  id, subject_user_id, skill_id, assessment_id, rubric_version_id,
  issued_by, issued_at, valid_until, integrity_hash, visibility, source_type
evidence_revocation
  evidence_id, reason_code, revoked_by, revoked_at, note
job
  id, org_id, current_version_id, state, apply_policy(verified_required|open)
application
  id, job_id, user_id, state, profile_snapshot(jsonb), evidence_snapshot(jsonb),
  idempotency_key, created_at
```

## 3. Конечные автоматы

| Сущность | Состояния и переходы |
|---|---|
| `lab_session` | `provisioning → running ↔ paused → finished`; `running/paused → expired → destroyed`; `* → failed → destroyed` |
| `submission` | `draft → submitted → in_review → needs_revision → submitted …`; `in_review → finalized`; `finalized → appealed → finalized` |
| `assessment` | `pending_auto → pending_review → (second_review) → finalized`; `finalized → superseded` (только новой оценкой) |
| `job` | `draft → pending_review → published ↔ paused → closed/expired`; `pending_review → rejected → draft` |
| `application` | `submitted → screening → shortlisted → assessment → interview → offer → hired`; из любого активного в `rejected`; из любого активного в `withdrawn` (инициатор кандидат) |
| `org_verification` | `pending → approved / rejected / needs_info` |
| `contact_request` | `requested → granted / declined / expired`; `granted → revoked` |

Любой недопустимый переход возвращает `409` с кодом `invalid_transition`. Каждый переход пишет `application_event`/`audit_event` с автором.

## 4. Инварианты (проверяются тестами)

1. Evidence существует только при `assessment.verdict = pass` и `gate_reproduced = true`.
2. У одной финализированной версии отправки ровно одна финальная оценка. Пересмотр создаёт новую.
3. `reviewer_id ≠ submission.user_id`. Второй ревьюер ≠ первый.
4. `lab_trace_event` не может быть создан клиентом или ревьюером. Подпись проверяется.
5. Видимость `evidence` не шире видимости профиля, если кандидат не открыл отдельно.
6. Применённый отклик хранит снимок. Последующие правки профиля не меняют снимок.
7. Организация без `approved` верификации не может публиковать вакансии и писать кандидатам.
8. Любая запись, доступная по объекту, проходит `policies.py`. Прямой доступ по идентификатору без проверки владельца запрещён.
9. Удаление пользователя обезличивает связанные записи согласно retention-политике, но не ломает ссылочную целостность отзыва evidence и аудита.

## 5. Индексы и уникальность (минимум)

- `identity(email_normalized)` уникален среди подтверждённых.
- `skill(slug)` уникален; `skill_alias(locale, normalized)` уникален по локали.
- `application(job_id, user_id)` уникален среди активных.
- `outbox_event(event_id)`, `notification_delivery(event_id, recipient, channel)` уникальны.
- `evidence(subject_user_id, skill_id, valid_until)` для быстрого покрытия.
- `lab_session(user_id, state)` частичный по активным (не более K активных сессий на пользователя).
- `audit_event(occurred_at)` для выборок по периоду.

## 6. События outbox (основные)

`user.registered`, `user.email_verified`, `lab.session_started`, `lab.session_expired`, `submission.submitted`, `assessment.finalized`, `evidence.issued`, `evidence.revoked`, `job.published`, `application.submitted`, `application.status_changed`, `contact.requested`, `contact.granted`. Каждое содержит `event_id`, `occurred_at`, ссылку на агрегат, без персональных данных в payload (только идентификаторы).
