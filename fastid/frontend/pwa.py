import json

from fastid.core.assets import get_assets_version
from fastid.core.config import core_settings
from fastid.core.i18n import translate
from fastid.core.urls import join_url_path
from fastid.frontend.schemas import WebAppManifest, WebManifestIcon
from fastid.settings.utils import runtime_settings

MAX_SHORT_NAME_LENGTH = 12
LIGHT_BACKGROUND_COLOR = "#ffffff"


def _shorten_app_name(title: str) -> str:
    cleaned = title.strip() or "FastID"
    if len(cleaned) <= MAX_SHORT_NAME_LENGTH:
        return cleaned
    return cleaned[:MAX_SHORT_NAME_LENGTH].rstrip()


def build_web_manifest() -> WebAppManifest:
    """Build the runtime Web App Manifest reflecting active branding and theme settings."""
    title = runtime_settings.get_branding_title()
    appearance = runtime_settings.get_appearance_context()
    prefix = core_settings.frontend_path
    root_url = join_url_path(prefix, "")

    return WebAppManifest(
        id=root_url,
        name=title,
        short_name=_shorten_app_name(title),
        description=translate("Secure authentication and account management for %(title)s.", title=title),
        start_url=root_url,
        scope=root_url,
        display="standalone",
        background_color=LIGHT_BACKGROUND_COLOR,
        theme_color=appearance.accent_color,
        icons=[
            WebManifestIcon(
                src=join_url_path(prefix, "static/icons/icon-192.png"),
                sizes="192x192",
                type="image/png",
                purpose="any",
            ),
            WebManifestIcon(
                src=join_url_path(prefix, "static/icons/icon-512.png"),
                sizes="512x512",
                type="image/png",
                purpose="any",
            ),
            WebManifestIcon(
                src=join_url_path(prefix, "static/icons/icon-maskable-512.png"),
                sizes="512x512",
                type="image/png",
                purpose="maskable",
            ),
        ],
    )


def build_service_worker() -> str:
    """Render the root-scoped Service Worker script.

    Security invariant: only static assets under ``/static/`` and the dedicated
    ``/offline`` fallback page are ever stored in Cache Storage. API, OAuth,
    authentication, account, and admin endpoints are strictly excluded from caching.
    """
    asset_v = get_assets_version()
    prefix = core_settings.frontend_path
    cache_name = f"fastid-static-{asset_v}"
    offline_url = join_url_path(prefix, "offline")
    static_prefix = f"{join_url_path(prefix, 'static')}/"

    precache_urls = [
        offline_url,
        f"{join_url_path(prefix, 'static/css/fastid.css')}?v={asset_v}",
        join_url_path(prefix, "static/fonts/inter.css"),
        f"{join_url_path(prefix, 'static/js/base.js')}?v={asset_v}",
        join_url_path(prefix, "static/assets/favicon.png"),
        join_url_path(prefix, "static/icons/icon-192.png"),
        join_url_path(prefix, "static/icons/icon-512.png"),
    ]

    never_cache_prefixes = [
        f"{join_url_path(core_settings.api_path, '')}/",
        "/api/",
        f"{join_url_path(core_settings.admin_path, '')}/",
        "/admin/",
        join_url_path(prefix, "oauth") + "/",
        join_url_path(prefix, "login"),
        join_url_path(prefix, "register"),
        join_url_path(prefix, "logout"),
        join_url_path(prefix, "authorize"),
        join_url_path(prefix, "consent"),
        join_url_path(prefix, "profile"),
        join_url_path(prefix, "settings"),
        join_url_path(prefix, "restore"),
        join_url_path(prefix, "verify-action"),
        join_url_path(prefix, "change-password"),
        join_url_path(prefix, "change-email"),
        join_url_path(prefix, "delete-account"),
        join_url_path(prefix, "recover-password"),
        join_url_path(prefix, "assets") + "/",
        join_url_path(prefix, ".well-known") + "/",
        "/metrics",
        "/health",
        "/readiness",
        join_url_path(prefix, "manifest.webmanifest"),
        join_url_path(prefix, "sw.js"),
    ]
    # Deduplicate while preserving order.
    unique_never_cache = list(dict.fromkeys(never_cache_prefixes))
    api_exact = join_url_path(core_settings.api_path, "")
    admin_exact = join_url_path(core_settings.admin_path, "")
    oauth_exact = join_url_path(prefix, "oauth")

    return f"""'use strict';

const CACHE_NAME = {json.dumps(cache_name)};
const OFFLINE_URL = {json.dumps(offline_url)};
const STATIC_PREFIX = {json.dumps(static_prefix)};
const PRECACHE_URLS = {json.dumps(precache_urls, indent=4)};
const NEVER_CACHE_EXACT = new Set({json.dumps([api_exact, "/api", admin_exact, "/admin", oauth_exact])});
const NEVER_CACHE_PREFIXES = {json.dumps(unique_never_cache, indent=4)};

function isSensitivePath(pathname) {{
    if (NEVER_CACHE_EXACT.has(pathname)) {{
        return true;
    }}
    return NEVER_CACHE_PREFIXES.some((prefix) => pathname === prefix || pathname.startsWith(prefix));
}}

function isCacheableStaticPath(pathname) {{
    return !isSensitivePath(pathname) && pathname.startsWith(STATIC_PREFIX);
}}

self.addEventListener("install", (event) => {{
    event.waitUntil(
        caches
            .open(CACHE_NAME)
            .then((cache) => cache.addAll(PRECACHE_URLS))
            .then(() => self.skipWaiting()),
    );
}});

self.addEventListener("activate", (event) => {{
    event.waitUntil(
        caches
            .keys()
            .then((keys) =>
                Promise.all(keys.filter((key) => key !== CACHE_NAME).map((key) => caches.delete(key))),
            )
            .then(() => self.clients.claim()),
    );
}});

self.addEventListener("fetch", (event) => {{
    const {{ request }} = event;
    if (request.method !== "GET") {{
        return;
    }}

    const url = new URL(request.url);
    if (url.origin !== self.location.origin) {{
        return;
    }}

    // Security invariant: never cache API, auth, OAuth, account, or admin responses.
    if (isCacheableStaticPath(url.pathname)) {{
        event.respondWith(
            caches.match(request).then((cached) => {{
                if (cached) {{
                    return cached;
                }}
                return fetch(request).then((response) => {{
                    if (response.ok && response.type === "basic") {{
                        const copy = response.clone();
                        event.waitUntil(caches.open(CACHE_NAME).then((cache) => cache.put(request, copy)));
                    }}
                    return response;
                }});
            }}),
        );
        return;
    }}

    if (request.mode === "navigate") {{
        event.respondWith(
            fetch(request).catch(async () => {{
                const cachedOffline = await caches.match(OFFLINE_URL);
                if (cachedOffline) {{
                    return cachedOffline;
                }}
                return new Response("Offline", {{
                    status: 503,
                    statusText: "Service Unavailable",
                    headers: {{ "Content-Type": "text/plain; charset=utf-8" }},
                }});
            }}),
        );
    }}
}});
"""
