"""The emails we send, in the languages of the site."""

from app.core.config import settings
from app.infrastructure.email import Email
from app.schemas.common import Language

_VERIFY: dict[Language, tuple[str, str]] = {
    "ru": (
        "Подтвердите почту",
        "Добро пожаловать в Usta!\n\nПодтвердите адрес почты:\n{link}\n\nСсылка действует {hours} ч.",
    ),
    "ky": (
        "Почтаңызды ырастаңыз",
        "Usta'га кош келиңиз!\n\nПочта дарегиңизди ырастаңыз:\n{link}\n\nШилтеме {hours} саат иштейт.",
    ),
    "en": (
        "Confirm your email",
        "Welcome to Usta!\n\nConfirm your email address:\n{link}\n\nThe link is valid for {hours} hours.",
    ),
}
_RESET: dict[Language, tuple[str, str]] = {
    "ru": (
        "Сброс пароля",
        "Кто-то попросил сбросить пароль от вашего аккаунта в Usta.\n\nЗадайте новый пароль:\n{link}\n\n"
        "Ссылка действует {minutes} мин. Если это были не вы, ничего не делайте.",
    ),
    "ky": (
        "Сырсөздү калыбына келтирүү",
        "Кимдир бирөө Usta'дагы аккаунтуңуздун сырсөзүн өзгөртүүнү суранды.\n\nЖаңы сырсөз коюңуз:\n"
        "{link}\n\nШилтеме {minutes} мүнөт иштейт. Бул сиз эмес болсоңуз, эч нерсе кылбаңыз.",
    ),
    "en": (
        "Reset your password",
        "Someone asked to reset the password for your Usta account.\n\nChoose a new password:\n{link}\n\n"
        "The link is valid for {minutes} minutes. If it was not you, ignore this email.",
    ),
}


def verify_address(to: str, token: str, lang: Language) -> Email:
    subject, body = _VERIFY[lang]
    link = f"{settings.FRONTEND_URL}/{lang}/verify-email?token={token}"
    return Email(to, subject, body.format(link=link, hours=settings.EMAIL_VERIFICATION_EXPIRE_HOURS))


def reset_link(token: str, lang: Language) -> str:
    return f"{settings.FRONTEND_URL}/{lang}/reset-password?token={token}"


def reset_password(to: str, token: str, lang: Language) -> Email:
    subject, body = _RESET[lang]
    link = reset_link(token, lang)
    return Email(to, subject, body.format(link=link, minutes=settings.PASSWORD_RESET_EXPIRE_MINUTES))
