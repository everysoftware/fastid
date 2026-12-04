from typing import cast

from starlette.routing import Route

from fastid.api.routing import api_router
from fastid.auth.dependencies import auth_flows


def _route(path: str) -> Route:
    return cast(Route, next(route for route in api_router.routes if getattr(route, "path", None) == path))


def test_token_endpoint_does_not_resolve_global_auth_flows() -> None:
    token_route = _route("/token")
    dependency_calls = {dependency.call for dependency in token_route.dependant.dependencies}

    assert dependency_calls.isdisjoint(auth_flows)


def test_protected_api_keeps_global_auth_flows() -> None:
    apps_route = _route("/apps")
    dependency_calls = {dependency.call for dependency in apps_route.dependant.dependencies}

    assert set(auth_flows).issubset(dependency_calls)
