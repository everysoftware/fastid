import json
import secrets
import smtplib
from uuid import UUID

from fastid.auth.exceptions import EmailNotFoundError, InvalidTokenError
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
from fastid.notify.utils import format_otp_contact, resolve_user_contact, verify_stored_otp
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
        contact = self._resolve_email_contact(user, contact)
        subject, content = await self._render_email_content(user, dto)
        await self.mail.send(contact=contact, subject=subject, content=content)
        await self._record_notification(user.id, NotificationType.email, dto)

    async def push_telegram(self, user: User, dto: PushNotificationRequest, contact: Contact | None = None) -> None:
        if not runtime_settings.get_bool("integrations.telegram_notification_enabled"):
            raise MethodDisabledError
        contact = self._resolve_telegram_contact(user, contact)
        content = await self._render_telegram_content(user, dto)
        await self.telegram.send(contact=contact, content=content)
        await self._record_notification(user.id, NotificationType.telegram, dto)

    @staticmethod
    def _resolve_email_contact(user: User, contact: Contact | None) -> Contact:
        if contact is None:
            try:
                contact = user.email_contact()
            except ValueError as e:
                raise NoEmailError from e
        assert contact.type == ContactType.email
        return contact

    @staticmethod
    def _resolve_telegram_contact(user: User, contact: Contact | None) -> Contact:
        if contact is None:
            try:
                contact = user.telegram_contact()
            except ValueError as e:
                raise NoTelegramIDError from e
        assert contact.type == ContactType.telegram
        return contact

    async def _render_email_content(self, user: User, dto: PushNotificationRequest) -> tuple[str, str]:
        async with self.uow:
            base = await self.uow.email_templates.find(EmailTemplateSlugSpecification("base"))
            try:
                main = await self.uow.email_templates.find(EmailTemplateSlugSpecification(dto.template))
            except NoResultFoundError as e:
                raise TemplateNotFoundError from e

        base_template = jinja_env.from_string(base.source)
        main_template = jinja_env.from_string(main.source)
        content = main_template.render(
            base=base_template,
            user=user,
            from_name=runtime_settings.get_notify_from(),
            **dto.context,
        )
        return main.subject, content

    async def _render_telegram_content(self, user: User, dto: PushNotificationRequest) -> str:
        async with self.uow:
            try:
                template = await self.uow.telegram_templates.find(TelegramTemplateSlugSpecification(dto.template))
            except NoResultFoundError as e:
                raise TemplateNotFoundError from e

        jinja_template = jinja_env.from_string(template.source)
        return jinja_template.render(user=user, **dto.context)

    async def _record_notification(
        self,
        user_id: UUID,
        notification_type: NotificationType,
        dto: PushNotificationRequest,
    ) -> None:
        notification = Notification(
            user_id=user_id,
            type=notification_type,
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
        code = await self._generate_otp(user, action=dto.action, contact=format_otp_contact(contact))
        request = PushNotificationRequest(template="code", context={"code": code})
        await self.push(user, request, contact)

    async def validate_otp(
        self,
        user: User,
        code: str,
        *,
        expected_action: UserAction | None = None,
        expected_contact: str | None = None,
    ) -> None:
        try:
            stored = await self.cache.pop(f"otp:users:{user.id}")
        except KeyNotFoundError as e:
            raise WrongCodeError from e
        verify_stored_otp(stored, code, expected_action=expected_action, expected_contact=expected_contact)

    async def verify_otp(self, user: User | None, dto: VerifyOTPRequest) -> str:
        if dto.action == UserAction.recover_password:
            if not dto.email:
                raise EmailNotFoundError
            user = await self._get_user_by_email(dto.email)
        if user is None:
            raise InvalidTokenError
        await self.validate_otp(user, dto.code, expected_action=dto.action, expected_contact=dto.email)
        contact = resolve_user_contact(user, dto.email)
        return await self._issue_verify_token(user, dto.action, contact)

    async def _issue_verify_token(self, user: User, action: UserAction, contact: str) -> str:
        jti = secrets.token_urlsafe(32)
        await self.cache.set(
            f"verify:jti:{jti}",
            json.dumps({"sub": str(user.id), "action": str(action), "contact": contact}),
            expire=jwt_backend.get_lifetime("verify"),
        )
        token_data = jwt_backend.create(
            "verify",
            JWTPayload(
                sub=str(user.id),
                jti=jti,
                action=str(action),
                contact=contact,
                aud=self.server_url,
            ),
            issuer=self.server_url,
        )
        return token_data[0]

    @transactional
    async def _get_user_by_email(self, email: str) -> User:
        try:
            return await self.uow.users.find(EmailUserSpecification(email))
        except NoResultFoundError as e:
            raise EmailNotFoundError from e

    async def _generate_otp(self, user: User, *, action: UserAction, contact: str) -> str:
        code = generate_otp()
        await self.cache.set(
            f"otp:users:{user.id}",
            json.dumps({"code": code, "action": str(action), "contact": contact}),
            expire=runtime_settings.get_int("auth.verification_code_expires_in"),
        )
        return code
