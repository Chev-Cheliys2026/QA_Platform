from typing import NamedTuple

from django.conf import settings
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
    return render_email(copy, language, link)


def render_email(copy: EmailCopy, language: str, link: str) -> RenderedEmail:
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


NOTICE_ROUTES = {
    "employer_task.updated": "jobs/tasks",
    "assessment.finalized": "lab",
    "application.status_changed": "jobs/applications",
    "application.contact_requested": "jobs/applications",
}
NOTICE_COPY = {
    "uz-Latn-UZ": {
        "employer_task.updated": (
            "Ish beruvchi topshirig‘i yangilandi",
            "Yangi holatni hisobingizda ko‘ring.",
        ),
        "assessment.finalized": (
            "Tekshiruv yakunlandi",
            "Hisobingizda tekshiruv natijasini ko‘ring.",
        ),
        "application.status_changed": (
            "Ariza holati yangilandi",
            "Arizaning joriy holatini ko‘ring.",
        ),
        "application.contact_requested": (
            "Aloqa ma’lumotlari so‘raldi",
            "Arizangizda so‘rovni ko‘rib chiqing. Ma’lumot ulashish ixtiyoriy.",
        ),
    },
    "ru-UZ": {
        "employer_task.updated": (
            "Обновилось задание работодателя",
            "Посмотрите новый статус в личном кабинете.",
        ),
        "assessment.finalized": ("Проверка завершена", "Посмотрите итог проверки в аккаунте."),
        "application.status_changed": (
            "Статус отклика обновлён",
            "Посмотрите текущий статус отклика.",
        ),
        "application.contact_requested": (
            "Запрошены контактные данные",
            "Посмотрите запрос в отклике. Вы сами решаете, делиться ли контактами.",
        ),
    },
    "en": {
        "employer_task.updated": (
            "An employer assignment was updated",
            "Open your account to review the latest status.",
        ),
        "assessment.finalized": ("Review complete", "View your review result in your account."),
        "application.status_changed": (
            "Application status updated",
            "View the current application status.",
        ),
        "application.contact_requested": (
            "Contact details requested",
            "Check the request in your application. Sharing your contact details is optional.",
        ),
    },
}
NOTICE_FOOTER = {
    "uz-Latn-UZ": ("Hisobga o‘tish", "Xatlarni hisob sozlamalarida boshqarishingiz mumkin."),
    "ru-UZ": ("Открыть аккаунт", "Управлять письмами можно в настройках аккаунта."),
    "en": ("Open account", "Manage these emails in your account settings."),
}


def render_notice_email(*, kind: str, locale: str) -> RenderedEmail:
    language = locale if locale in NOTICE_COPY else "uz-Latn-UZ"
    title, explanation = NOTICE_COPY[language][kind]
    button, footer = NOTICE_FOOTER[language]
    link = f"{settings.AUTH_BASE_URL.rstrip('/')}/{NOTICE_ROUTES[kind]}"
    return render_email(EmailCopy(f"QA Uz: {title}", explanation, button, footer), language, link)
