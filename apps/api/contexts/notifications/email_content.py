from typing import NamedTuple

from django.utils.html import format_html


class EmailCopy(NamedTuple):
    subject: str
    explanation: str
    button: str
    ignore: str


class RenderedEmail(NamedTuple):
    subject: str
    text: str
    html: str


AUTH_EMAIL_COPY = {
    "uz-Latn-UZ": {
        "auth.verify_email": EmailCopy(
            "QA Uz: emailingizni tasdiqlang",
            "QA Uz hisobingizni faollashtirish uchun emailingizni tasdiqlang.",
            "Emailni tasdiqlash",
            "Agar hisob yaratmagan bo‘lsangiz, bu xatni e’tiborsiz qoldiring.",
        ),
        "auth.reset_password": EmailCopy(
            "QA Uz: parolni tiklash",
            "QA Uz hisobingiz uchun yangi parol o‘rnating.",
            "Parolni tiklash",
            "Agar parolni tiklashni so‘ramagan bo‘lsangiz, bu xatni e’tiborsiz qoldiring.",
        ),
    },
    "ru-UZ": {
        "auth.verify_email": EmailCopy(
            "QA Uz: подтвердите email",
            "Подтвердите адрес электронной почты, чтобы активировать аккаунт QA Uz.",
            "Подтвердить email",
            "Если вы не создавали аккаунт, проигнорируйте это письмо.",
        ),
        "auth.reset_password": EmailCopy(
            "QA Uz: сброс пароля",
            "Установите новый пароль для аккаунта QA Uz.",
            "Сбросить пароль",
            "Если вы не запрашивали сброс пароля, проигнорируйте это письмо.",
        ),
    },
    "en": {
        "auth.verify_email": EmailCopy(
            "QA Uz: verify your email",
            "Verify your email address to activate your QA Uz account.",
            "Verify email",
            "If you did not create an account, ignore this email.",
        ),
        "auth.reset_password": EmailCopy(
            "QA Uz: reset your password",
            "Set a new password for your QA Uz account.",
            "Reset password",
            "If you did not request a password reset, ignore this email.",
        ),
    },
}


def render_auth_email(*, kind: str, locale: str, link: str) -> RenderedEmail:
    language = locale if locale in AUTH_EMAIL_COPY else "uz-Latn-UZ"
    copy = AUTH_EMAIL_COPY[language][kind]
    text = f"{copy.subject}\n\n{copy.explanation}\n\n{link}\n\n{copy.ignore}\n"
    html = format_html(
        '<!doctype html><html lang="{}"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '</head><body style="margin:0;background:#f7f4ed;color:#14213d;'
        'font-family:Arial,sans-serif"><main style="max-width:520px;margin:auto;padding:24px">'
        '<h1 style="font-size:24px;line-height:1.35">{}</h1>'
        '<p style="line-height:1.55">{}</p><p>'
        '<a style="display:inline-block;padding:12px 16px;background:#14213d;color:#fff;'
        'border-radius:6px;text-decoration:underline" href="{}">{}</a></p>'
        '<p style="line-height:1.55">{}</p></main></body></html>',
        language,
        copy.subject,
        copy.explanation,
        link,
        copy.button,
        copy.ignore,
    )
    return RenderedEmail(copy.subject, text, html)
