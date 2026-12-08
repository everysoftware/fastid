import secrets

from fastid.auth.exceptions import EmailNotFoundError
from fastid.auth.models import User
from fastid.auth.repositories import EmailUserSpecification
from fastid.auth.schemas import Contact, ContactType
from fastid.auth.server import ServerURLDep
from fastid.cache.dependencies import CacheDep
from fastid.cache.exceptions import KeyNotFoundError
from fastid.core.base import UseCase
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
        if not runtime_settings.get_bool("email.smtp_enabled"):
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
            contact = user.find_priority_contact()
        match contact.type:
            case ContactType.email:
                return await self.push_email(user, dto, contact)
            case ContactType.telegram:
                return await self.push_telegram(user, dto, contact)
            case _:  # pragma: nocover
                raise InvalidContactTypeError

    async def push_otp(self, user: User | None, dto: SendOTPRequest) -> None:
        if dto.action == UserAction.recover_password:
            assert dto.email is not None
            user = await self._get_user_by_email(dto.email)
        assert user is not None
        contact = user.find_contact_for_otp(dto)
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
