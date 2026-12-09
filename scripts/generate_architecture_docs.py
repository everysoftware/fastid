"""Generate and validate FastID module architecture Mermaid diagrams from source AST."""

from __future__ import annotations

import argparse
import ast
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE_DIR = ROOT / "fastid"
OUTPUT_PATH = ROOT / "notes" / "architecture" / "modules.md"

DOMAIN_DESCRIPTIONS: dict[str, str] = {
    "admin": "Админ-панель SQLAdmin, управление пользователями, OAuth-провайдерами, шаблонами и системными настройками",
    "api": "Сборка FastAPI API-приложения, маршрутизация, обработчики ошибок и CORS",
    "apps": "OAuth2-приложения (клиенты), client_id/secret, redirect URI и брендинг приложений",
    "auth": "Аутентификация, OAuth2/OIDC гранты, TOTP MFA, Passkeys (WebAuthn), RBAC роли/разрешения и Token Introspection",
    "cache": "Абстракция кэша (RedisStorage) и распределённые блокировки (DistributedLock)",
    "core": "Базовые абстракции, конфигурация, i18n, lifespan, healthcheck и логирование",
    "database": "SQLAlchemy 2.0 async engine, SQLAlchemyUOW, базовый SQLAlchemyRepository, Specification и версионирование",
    "email": "SMTP-клиент и отправка писем",
    "frontend": "Пользовательский веб-интерфейс (login/register/consent/profile/settings), PWA, OIDC discovery/JWKS и legal-страницы",
    "integrations": "Внешние OAuth2/OIDC-клиенты (BaseOIDCClient, GenericOIDCClient, Google, Yandex, VK, Telegram) и Telegram Bot",
    "notify": "Уведомления (email/Telegram), OTP-коды верификации и Jinja2-шаблоны уведомлений",
    "oauth": "Привязка OAuth-аккаунтов, сервис управления встроенными/кастомными провайдерами и импорт аватаров",
    "plugins": "Плагины наблюдаемости (Prometheus-метрики, OpenTelemetry-трейсинг)",
    "profile": "Профиль пользователя, смена email/пароля, удаление аккаунта и хранение аватаров",
    "security": "JWTManager, PKCE, крипто-примитивы, Redis RateLimiter, HTTP/Cookie транспорты и подписи вебхуков",
    "settings": "Runtime-настройки системы (БД + Fernet-шифрование + in-process snapshot-кэш + ENV-приоритет) и фоны",
    "superuser": "Эндпоинты управления пользователями для суперпользователей",
    "webhooks": "Управление вебхуками, подписание и фоновая доставка событий",
}


@dataclass
class DomainInfo:
    name: str
    files: list[str] = field(default_factory=list)
    configs: list[str] = field(default_factory=list)
    public_classes: list[str] = field(default_factory=list)
    dependencies: set[str] = field(default_factory=set)


def scan_domains(package_dir: Path = PACKAGE_DIR) -> list[DomainInfo]:
    domains: dict[str, DomainInfo] = {}
    for entry in sorted(package_dir.iterdir()):
        if not entry.is_dir() or entry.name.startswith("_"):
            continue
        info = DomainInfo(name=entry.name)
        for py_file in sorted(entry.rglob("*.py")):
            rel = py_file.relative_to(entry).as_posix()
            if rel != "__init__.py":
                info.files.append(rel)
            _inspect_file(py_file, info)
        info.configs = sorted(set(info.configs))
        info.public_classes = sorted(set(info.public_classes))
        domains[entry.name] = info

    known = set(domains)
    for info in domains.values():
        info.dependencies = {dep for dep in info.dependencies if dep in known and dep != info.name}
    return [domains[name] for name in sorted(domains)]


def render_markdown(domains: list[DomainInfo]) -> str:
    lines: list[str] = [
        "# Архитектура модулей FastID",
        "",
        "> Автогенерируемый документ. Обновляется командой `.venv/bin/python scripts/generate_architecture_docs.py`.",
        "> Проверка актуальности: `.venv/bin/python scripts/generate_architecture_docs.py --check`.",
        "",
        "## Граф зависимостей доменов",
        "",
        "```mermaid",
        "flowchart LR",
    ]
    lines.extend(f'    {info.name}["{info.name}"]' for info in domains)
    lines.extend(f"    {info.name} --> {dep}" for info in domains for dep in sorted(info.dependencies))
    lines.extend(
        [
            "```",
            "",
            "## Карта доменов, конфигураций и зависимостей",
            "",
            "| Домен | Назначение | Конфиги (`BaseSettings`) | Зависимости от доменов | Ключевые файлы |",
            "| --- | --- | --- | --- | --- |",
        ]
    )
    for info in domains:
        desc = DOMAIN_DESCRIPTIONS.get(info.name, "Домен FastID")
        configs = ", ".join(f"`{c}`" for c in info.configs) if info.configs else "—"
        deps = ", ".join(f"`{d}`" for d in sorted(info.dependencies)) if info.dependencies else "—"
        files_preview = ", ".join(f"`{f}`" for f in info.files[:8])
        if len(info.files) > 8:  # noqa: PLR2004
            files_preview += f" (+{len(info.files) - 8})"
        lines.append(f"| `{info.name}` | {desc} | {configs} | {deps} | {files_preview} |")

    lines.extend(
        [
            "",
            "## Слойная схема типового домена",
            "",
            "```mermaid",
            "flowchart TD",
            '    Router["router.py (тонкие эндпоинты)"] --> Deps["dependencies.py (Annotated / Depends)"]',
            '    Router --> Schemas["schemas.py (Pydantic DTO)"]',
            '    Deps --> UseCase["use_cases.py / *_service.py (бизнес-логика)"]',
            '    UseCase --> Repo["repositories.py (Repository + Specification)"]',
            '    Repo --> Models["models.py (SQLAlchemy ORM)"]',
            '    UseCase --> Security["security/* (JWT, PKCE, Crypto, RateLimiter)"]',
            '    UseCase --> Settings["settings/* (runtime_settings)"]',
            '    UseCase --> Exceptions["exceptions.py (доменные исключения)"]',
            '    UseCase --> Utils["utils.py (вспомогательные функции)"]',
            "```",
            "",
            "## Поддержание актуальности",
            "",
            "1. При добавлении нового домена, конфигурации `BaseSettings` или кросс-доменных импортов запускайте:",
            "   ```bash",
            "   .venv/bin/python scripts/generate_architecture_docs.py",
            "   ```",
            "2. Для проверки отсутствия расхождений и соблюдения SRP (исключения только в `exceptions.py`, "
            "зависимости только в `dependencies.py`):",
            "   ```bash",
            "   .venv/bin/python scripts/generate_architecture_docs.py --check-srp",
            "   ```",
            "",
        ]
    )
    return "\n".join(lines)


def check_srp(package_dir: Path = PACKAGE_DIR) -> list[str]:
    """Verify via AST that exceptions, dependencies, and admin view helpers respect SRP."""
    violations: list[str] = []
    for py_file in sorted(package_dir.rglob("*.py")):
        rel = py_file.relative_to(ROOT).as_posix()
        is_admin_view = rel.startswith("fastid/admin/views/") and py_file.name not in {
            "__init__.py",
            "base.py",
            "utils.py",
        }
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=rel)
        for node in tree.body:
            if isinstance(node, ast.ClassDef) and node.name.endswith("Error") and py_file.name != "exceptions.py":
                violations.append(f"{rel}:{node.lineno}: exception class '{node.name}' must live in exceptions.py")
            if isinstance(node, ast.Assign) and py_file.name != "dependencies.py":
                violations.extend(
                    f"{rel}:{node.lineno}: FastAPI dependency '{target.id}' must live in dependencies.py"
                    for target in node.targets
                    if isinstance(target, ast.Name) and target.id.endswith("Dep")
                )
            if is_admin_view and isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                violations.append(
                    f"{rel}:{node.lineno}: helper function '{node.name}' in admin view must live in admin/utils.py"
                )
            if is_admin_view and isinstance(node, ast.ClassDef) and not node.name.endswith(("View", "Admin")):
                violations.append(
                    f"{rel}:{node.lineno}: non-view class '{node.name}' in admin view must live in admin/schemas.py"
                )
    return violations


def _inspect_file(py_file: Path, info: DomainInfo) -> None:
    tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("fastid."):
            parts = node.module.split(".")
            if len(parts) >= 2:  # noqa: PLR2004
                info.dependencies.add(parts[1])
        elif isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
            info.public_classes.append(node.name)
            for base in node.bases:
                if isinstance(base, ast.Name) and base.id == "BaseSettings":
                    info.configs.append(node.name)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate FastID architecture Mermaid docs and check SRP.")
    parser.add_argument("--check", action="store_true", help="Fail if notes/architecture/modules.md is out of date.")
    parser.add_argument("--check-srp", action="store_true", help="Fail if exceptions/dependencies violate SRP.")
    args = parser.parse_args(argv)

    if args.check_srp:
        violations = check_srp()
        if violations:
            for item in violations:
                sys.stderr.write(f"SRP violation: {item}\n")
            return 1
        return 0

    rendered = render_markdown(scan_domains())
    if args.check:
        if not OUTPUT_PATH.exists():
            sys.stderr.write(f"Missing {OUTPUT_PATH}. Run scripts/generate_architecture_docs.py.\n")
            return 1
        if OUTPUT_PATH.read_text(encoding="utf-8") != rendered:
            sys.stderr.write(f"{OUTPUT_PATH} is out of date. Run scripts/generate_architecture_docs.py.\n")
            return 1
        return 0

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(rendered, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
