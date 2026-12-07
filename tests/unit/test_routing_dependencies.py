from collections.abc import Iterator

from fastapi.dependencies.models import Dependant
from fastapi.routing import RouteContext, iter_route_contexts

from fastid.api.routing import api_router
from fastid.auth.dependencies import auth_flows
from fastid.auth.schemas import OAuth2TokenRequest


def _route(path: str) -> RouteContext:
    return next(route for route in iter_route_contexts(api_router.routes) if route.path == path)


def test_token_endpoint_does_not_resolve_global_auth_flows() -> None:
    token_route = _route("/token")
    dependency_calls = {dependency.call for dependency in token_route.dependant.dependencies}

    assert dependency_calls.isdisjoint(auth_flows)


def test_token_endpoint_parses_oauth_form_once() -> None:
    token_route = _route("/token")
    body_models = [
        field.field_info.annotation for dependant in _walk(token_route.dependant) for field in dependant.body_params
    ]

    assert body_models.count(OAuth2TokenRequest) == 1


def test_protected_api_keeps_global_auth_flows() -> None:
    apps_route = _route("/apps")
    dependency_calls = {dependency.call for dependency in apps_route.dependant.dependencies}

    assert set(auth_flows).issubset(dependency_calls)


def _walk(dependant: Dependant) -> Iterator[Dependant]:
    yield dependant
    for dependency in dependant.dependencies:
        yield from _walk(dependency)
