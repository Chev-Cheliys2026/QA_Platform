# G1 — ручное ревью безопасности auth

Статус автоматических проверок не заменяет ручной gate. Доставка писем в S1 проверена **только локально через Mailpit**; production-провайдер и домен остаются `VERIFY-EXTERNAL` (Q-10) до S6.

## Что проверить человеку

- [ ] В БД для email verification, password reset, invitation, 2FA challenge и session лежат только HMAC-дайджесты; сырого токена нет в outbox, логах, исключениях и admin/debug output.
- [ ] Ссылки verification/reset используют URL fragment (`#token=`), поэтому токен не попадает в access log и `Referer`; frontend не сохраняет его в query string, localStorage или аналитику.
- [ ] Повтор, истечение и отзыв каждого токена возвращают безопасную ошибку; второй reset отзывает первый, reset пароля отзывает все сессии.
- [ ] Cookie сессии имеет `HttpOnly`, `SameSite=Lax`, корректные `Secure` и TTL для production; все unsafe-запросы требуют CSRF.
- [ ] Регистрация, login и password reset не раскрывают наличие аккаунта ни телом ответа, ни заметной разницей времени.
- [ ] Троттлинг действует отдельно по IP и аккаунту; production-лимиты Q-17 требуется утвердить нагрузочным/security review.
- [ ] Argon2id-параметры и политика пароля приемлемы; production не стартует с demo-проверкой утёкших паролей (Q-18).
- [ ] Staff без подтверждённого TOTP не входит; recovery code одноразовый, TOTP secret зашифрован отдельным ключом.
- [ ] Invitation привязан к организации и нормализованному email, создаётся только owner, имеет TTL и одноразовость; ссылка возвращается только при `DEBUG=true` и `DEV_EXPOSE_INVITATION_LINKS=true`, письмо не отправляется.
- [ ] Outbox payload не содержит email, пароль, IP или сырой токен; повторная обработка уже закрытого события не отправляет второе письмо.
- [ ] Согласия append-only, содержат версию документа, цель и локаль; все тексты являются demo-шаблонами `LEGAL-REVIEW-REQUIRED`.
- [ ] В логах реального прогона Mailpit нет email, тела письма, отчётов и токенов; проверить также логи reverse proxy и error tracking.
- [ ] Production system checks отклоняют Mailpit/local SMTP, dev invitation links и demo breached-password checker.

## Локальный сценарий

1. Запустить `docker compose up --build --wait` и открыть Mailpit на `http://localhost:8025`.
2. Зарегистрировать demo-аккаунт, получить письмо, подтвердить email один раз и проверить отказ повтора.
3. Войти, ротировать сессию, проверить отказ старой cookie; запросить reset и проверить отзыв всех сессий.
4. Настроить TOTP, назначить demo staff через тест/fixture и проверить TOTP плюс одноразовый recovery code.
5. Создать demo-организацию/owner через тест, выдать invitation и проверить чужой email, повтор и истечение.

Gate G1 считается пройденным только после отметок и подписи назначенного security reviewer.
