from fastid.security.passkey_aaguid import resolve_passkey_name


def test_resolve_passkey_name_from_aaguid() -> None:
    assert resolve_passkey_name("fbfc3007-154e-4ecc-8c0b-6e020557d7bd") == "Apple Passwords"
    assert resolve_passkey_name("0BB43545-FD2C-4185-87DD-FEB0B2916ACE") == "Microsoft Edge"
    assert resolve_passkey_name("bada5566-a7aa-401f-bd96-45619a55120d") == "1Password"
    assert resolve_passkey_name("d548826e-79b4-db40-a3d8-11116f7e8349") == "Bitwarden"


def test_resolve_passkey_name_fallback_to_user_agent() -> None:
    edge_ua = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0"
    assert resolve_passkey_name("00000000-0000-0000-0000-000000000000", edge_ua) == "Microsoft Edge on macOS"
    assert resolve_passkey_name(None, None) == "Passkey"
