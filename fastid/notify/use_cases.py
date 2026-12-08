import secrets
import smtplib

from fastid.auth.exceptions import EmailNotFoundError
from fastid.auth.models import User
from fastid.auth.repositories import EmailUserSpecification
from fastid.auth.schemas import Contact, ContactType
from fastid.auth.server import ServerURLDep
from fastid.cache.dependencies import CacheDep
from fastid.cache.exceptions import KeyNotFoundError
from fastid.core.base import UseCase
from fastid.core.dependencies import log_provider
from fastid.database.dependencies import UOWRawDep, transactional
from fastid.database.exceptions import NoResultFoundError
from fastid.database.uow import SQLAlchemyUOW
from fastid.email.dependencies import MailDep
from fastid.integrations.dependencies import TelegramNotificationsDep
from fastid.notify.exceptions import (
    InvalidContactTypeError,
    MethodDisabledError,
    NoEmailError,
    NoTelegramIDError,
    NotificationDisabledError,
    TemplateNotFoundError,
    WrongCodeError,
)
from fastid.notify.models import Notification, NotificationType
from fastid.notify.repositories import EmailTemplateSlugSpecification, TelegramTemplateSlugSpecification
from fastid.notify.schemas import (
    PushNotificationRequest,
    SendOTPRequest,
    UserAction,
    VerifyOTPRequest,
)
from fastid.notify.templating import jinja_env
from fastid.security.crypto import generate_otp
from fastid.security.jwt import jwt_backend
from fastid.security.schemas import JWTPayload
from fastid.settings.utils import runtime_settings

logger = log_provider.logger(__name__)


class NotificationUseCases(UseCase):
    def __init__(
        self,
        uow: UOWRawDep,  # Due to background nature of notification use cases, use raw dependency
        mail: MailDep,
        telegram: TelegramNotificationsDep,
        cache: CacheDep,
        server_url: ServerURLDep,
    ) -> None:
        self.uow = SQLAlchemyUOW(uow.session_factory)
        self.mail = mail
        self.telegram = telegram
        self.cache = cache
        self.server_url = server_url

    async def push_email(self, user: User, dto: PushNotificationRequest, contact: Contact | None = None) -> None:
        if not runtime_settings.is_smtp_enabled():
            logger.info("Skipping email notification (%s): SMTP is disabled or host is not configured", dto.template)
            raise MethodDisabledError
        if contact is None:
            try:
                contact = user.email_contact()
            except ValueError as e:
                raise NoEmailError from e
        assert contact.type == ContactType.email

        async with self.uow:
            base = await self.uow.email_templates.find(EmailTemplateSlugSpecification("base"))
            base_template = jinja_env.from_string(base.source)

            try:
                main = await self.uow.email_templates.find(EmailTemplateSlugSpecification(dto.template))
            except NoResultFoundError as e:
                raise TemplateNotFoundError from e

        main_template = jinja_env.from_string(main.source)
        content = main_template.render(
            base=base_template,
            user=user,
            from_name=runtime_settings.get_notify_from(),
            **dto.context,
        )
        await self.mail.send(contact=contact, subject=main.subject, content=content)
        notification = Notification(
            user_id=user.id, type=NotificationType.email, template=dto.template, context=dto.context
        )
        async with self.uow:
            await self.uow.notifications.add(notification)

    async def push_telegram(self, user: User, dto: PushNotificationRequest, contact: Contact | None = None) -> None:
        if not runtime_settings.get_bool("integrations.telegram_notification_enabled"):
            raise MethodDisabledError
        if contact is None:
            try:
                contact = user.telegram_contact()
            except ValueError as e:
                raise NoTelegramIDError from e
        assert contact.type == ContactType.telegram

        async with self.uow:
            try:
                template = await self.uow.telegram_templates.find(TelegramTemplateSlugSpecification(dto.template))
            except NoResultFoundError as e:
                raise TemplateNotFoundError from e

        jinja_template = jinja_env.from_string(template.source)
        content = jinja_template.render(user=user, **dto.context)
        await self.telegram.send(contact=contact, content=content)
        notification = Notification(
            user_id=user.id,
            type=NotificationType.telegram,
            template=dto.template,
            context=dto.context,
        )
        async with self.uow:
            await self.uow.notifications.add(notification)

    async def push(self, user: User, dto: PushNotificationRequest, contact: Contact | None = None) -> None:
        if contact is None:
            try:
                contact = user.find_priority_contact()
            except ValueError as e:
                raise NotificationDisabledError from e
        match contact.type:
            case ContactType.email:
                return await self.push_email(user, dto, contact)
            case ContactType.telegram:
                return await self.push_telegram(user, dto, contact)
            case _:  # pragma: nocover
                raise InvalidContactTypeError

    async def push_optional(self, user: User, dto: PushNotificationRequest) -> None:
        """Send a best-effort notification when at least one user delivery channel is enabled."""
        if not (user.is_email_available() or user.is_telegram_available()):
            logger.debug("Skipping %s notification for user %s: no enabled delivery channel", dto.template, user.id)
            return
        try:
            await self.push(user, dto)
        except (MethodDisabledError, NotificationDisabledError):
            logger.debug("Skipping %s notification for user %s: delivery channel disabled", dto.template, user.id)
        except (OSError, smtplib.SMTPException):
            logger.warning(
                "Failed to deliver optional %s notification for user %s", dto.template, user.id, exc_info=True
            )

    def ensure_otp_available(self, user: User | None, dto: SendOTPRequest) -> None:
        """Validate that an enabled notification channel can deliver the requested OTP."""
        if dto.action == UserAction.change_email and dto.email:
            if not runtime_settings.is_smtp_enabled():
                raise MethodDisabledError
            return
        if not runtime_settings.is_smtp_enabled() and not runtime_settings.get_bool(
            "integrations.telegram_notification_enabled"
        ):
            raise NotificationDisabledError
        if user is not None:
            try:
                user.find_contact_for_otp(dto)
            except ValueError as e:
                raise NotificationDisabledError from e

    async def push_otp(self, user: User | None, dto: SendOTPRequest) -> None:
        if dto.action == UserAction.recover_password:
            assert dto.email is not None
            user = await self._get_user_by_email(dto.email)
        assert user is not None
        try:
            contact = user.find_contact_for_otp(dto)
        except ValueError as e:
            raise NotificationDisabledError from e
        code = await self._generate_otp(user)
        request = PushNotificationRequest(template="code", context={"code": code})
        await self.push(user, request, contact)

    async def validate_otp(self, user: User, code: str) -> None:
        try:
            user_code = await self.cache.pop(f"otp:users:{user.id}")
        except KeyNotFoundError as e:
            raise WrongCodeError from e
        if not secrets.compare_digest(user_code, code):
            raise WrongCodeError

    async def verify_otp(self, user: User | None, dto: VerifyOTPRequest) -> str:
        if dto.action == UserAction.recover_password:
            assert dto.email is not None
            user = await self._get_user_by_email(dto.email)
        assert user is not None
        await self.validate_otp(user, dto.code)
        token_data = jwt_backend.create("verify", JWTPayload(sub=str(user.id)), issuer=self.server_url)
        return token_data[0]

    @transactional
    async def _get_user_by_email(self, email: str) -> User:
        try:
            return await self.uow.users.find(EmailUserSpecification(email))
        except NoResultFoundError as e:
            raise EmailNotFoundError from e

    async def _generate_otp(self, user: User) -> str:
        code = generate_otp()
        await self.cache.set(
            f"otp:users:{user.id}",
            code,
            expire=runtime_settings.get_int("auth.verification_code_expires_in"),
        )
        return code
