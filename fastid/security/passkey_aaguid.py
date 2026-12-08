"""Resolve human-readable passkey authenticator names from WebAuthn AAGUIDs."""

ZERO_AAGUID = "00000000-0000-0000-0000-000000000000"

# Well-known passkey provider and security key AAGUIDs (lowercase hyphenated UUIDs).
KNOWN_AAGUIDS: dict[str, str] = {
    "fbfc3007-154e-4ecc-8c0b-6e020557d7bd": "Apple Passwords",
    "adce0002-35bc-c60a-648b-0b25f1f05503": "Chrome on Mac",
    "b93fd961-f2e6-462f-b122-82002247de78": "Chrome on Android",
    "ea9b8d66-4d01-1d21-3ce4-b6b48cb575d4": "Google Password Manager",
    "0bb43545-fd2c-4185-87dd-feb0b2916ace": "Microsoft Edge",
    "32550e31-b71d-4d28-9202-6c26e373a496": "Microsoft Edge",
    "08987058-cadc-4b81-b6e1-30de50dcbe96": "Windows Hello",
    "9ddd1817-af5a-4672-a2b9-3e3dd95000a9": "Windows Hello",
    "6028b017-b1d4-4c02-b4b3-afcdafc96bb2": "Windows Hello",
    "bada5566-a7aa-401f-bd96-45619a55120d": "1Password",
    "d548826e-79b4-db40-a3d8-11116f7e8349": "Bitwarden",
    "531126d6-e717-415c-9320-3d9aa6981239": "Dashlane",
    "8c103978-90b5-4a47-98b8-138477e013f4": "Proton Pass",
    "fdb141b2-5d84-443e-8a35-4698c205a502": "KeePassXC",
    "0ea242b4-43c4-4a1b-8b17-dd6d0b6baec6": "KeePassDX",
    "de1e552d-db1d-4423-a619-566b625cdc84": "NordPass",
    "53414d53-554e-4700-0000-000000000000": "Samsung Pass",
    "cc45f64e-52a2-451b-831a-4edd8022a202": "Microsoft Authenticator",
    "c62441b6-9127-4496-8c54-205543e2524c": "Enpass",
    "b5397666-4885-aa6b-cebf-e52262a439a2": "Chromium Browser",
    "2fc0579f-8113-47ea-b116-bb5a8db9202a": "YubiKey 5 Series",
    "ee882879-721c-4913-9775-3dfcce97072a": "YubiKey 5",
    "c5ef55ff-ad9a-4b9f-b580-adebafe026d0": "YubiKey 5Ci",
    "fa2b99dc-9e39-4257-8f92-4a30d23c4118": "YubiKey 5 FIPS",
    "f8a011f3-8c0a-4d15-8006-17111f9edc7d": "YubiKey Bio",
    "cb69481e-8ff7-4093-93f5-53ff5c8a2639": "YubiKey Security Key",
    "a4e9fc6d-4cbe-4758-b8ba-37598bb5bbaa": "YubiKey Security Key",
    "d8522d9f-575b-4866-88a9-ba99fa02f35b": "YubiKey 5",
    "a9095fa0-81a3-4c9b-8309-3824b4202e82": "Nitrokey 3",
    "8876631b-d4a0-427f-5773-0ec71c9e0279": "SoloKey",
    "42b4fb4a-2866-43b2-9bf7-6c6669c2e5d3": "Google Titan Security Key",
}


BROWSER_TOKENS: tuple[tuple[tuple[str, ...], str], ...] = (
    (("edg/", "edgios/", "edga/"), "Microsoft Edge"),
    (("firefox/", "fxios/"), "Firefox"),
    (("chrome/", "crios/"), "Chrome"),
    (("safari/",), "Safari"),
)

PLATFORM_TOKENS: tuple[tuple[tuple[str, ...], str], ...] = (
    (("iphone",), "iPhone"),
    (("ipad",), "iPad"),
    (("mac os x", "macintosh"), "macOS"),
    (("windows",), "Windows"),
    (("android",), "Android"),
    (("linux",), "Linux"),
)


def _match_token(ua: str, table: tuple[tuple[tuple[str, ...], str], ...]) -> str:
    for tokens, label in table:
        if any(token in ua for token in tokens):
            return label
    return ""


def _name_from_user_agent(user_agent: str | None) -> str | None:
    if not user_agent:
        return None
    ua = user_agent.lower()
    browser = _match_token(ua, BROWSER_TOKENS)
    platform = _match_token(ua, PLATFORM_TOKENS)
    if browser and platform:
        return f"{browser} on {platform}"
    return browser or platform or None


def resolve_passkey_name(aaguid: str | None, user_agent: str | None = None) -> str:
    if aaguid:
        normalized = aaguid.strip().lower()
        if normalized and normalized != ZERO_AAGUID:
            known = KNOWN_AAGUIDS.get(normalized)
            if known:
                return known
    return _name_from_user_agent(user_agent) or "Passkey"
