"""Mocked transport tests for the export browser's deny-by-default boundary."""

from unittest.mock import Mock

import pytest

from app.export import _Guard


WEB = "https://worksheet.example"
API = "https://supabase.example"


def http_route(method, url, status=200):
    route = Mock()
    route.request.method = method
    route.request.url = url
    response = route.fetch.return_value
    response.status = status
    return route, response


def test_guard_fetches_only_the_permitted_hop_and_disposes_response():
    guard = _Guard(WEB, API)
    route, response = http_route("GET", f"{WEB}/worksheet")
    guard(route)
    route.fetch.assert_called_once_with(max_redirects=0, timeout=15_000)
    route.fulfill.assert_called_once_with(response=response)
    response.dispose.assert_called_once_with()
    route.continue_.assert_not_called()
    route.abort.assert_not_called()


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
def test_guard_does_not_release_redirects_to_browser(status):
    guard = _Guard(WEB, API)
    route, response = http_route("GET", f"{WEB}/worksheet?sheet=123", status)
    guard(route)
    route.fetch.assert_called_once_with(max_redirects=0, timeout=15_000)
    response.dispose.assert_called_once_with()
    route.abort.assert_called_once_with()
    route.fulfill.assert_not_called()
    route.continue_.assert_not_called()
    assert guard.blocked == ["REDIRECT worksheet.example/worksheet"]


def test_guard_aborts_disallowed_requests_before_fetching():
    guard = _Guard(WEB, API)
    route, _ = http_route("PATCH", f"{API}/rest/v1/worksheet_sheets")
    guard(route)
    route.abort.assert_called_once_with()
    route.fetch.assert_not_called()
    route.continue_.assert_not_called()


def test_guard_does_not_fall_back_to_network_if_fetch_fails():
    guard = _Guard(WEB, API)
    route, _ = http_route("GET", f"{WEB}/worksheet")
    route.fetch.side_effect = TimeoutError
    guard(route)
    route.abort.assert_called_once_with()
    route.fulfill.assert_not_called()
    route.continue_.assert_not_called()


def test_guard_installs_a_socket_handler_that_never_connects_to_server():
    guard, context = _Guard(WEB, API), Mock()
    guard.install(context)
    context.route.assert_called_once_with("**/*", guard)
    pattern, handler = context.route_web_socket.call_args.args
    assert pattern == "**/*"
    socket = Mock(url="wss://supabase.example/realtime/v1/websocket?apikey=not-logged")
    handler(socket)
    socket.close.assert_called_once_with(code=1008, reason="Export browser does not use WebSockets")
    socket.connect_to_server.assert_not_called()
    assert guard.blocked == ["WEBSOCKET supabase.example/realtime/v1/websocket"]


@pytest.mark.parametrize(
    "path",
    ["/rest/v1/rpc/get_sheet_item_counts", "/rest/v1/rpc/count_workbook_items_by_sheet",
     "/functions/v1/data-query", "/functions/v1/credit-balance"],
)
def test_read_post_exceptions_require_exact_routes_and_methods(path):
    guard = _Guard(WEB, API)
    assert guard.allows("POST", API + path)
    assert guard.allows("OPTIONS", API + path)
    assert not guard.allows("DELETE", API + path)
    assert not guard.allows("POST", API + path + "/extra")
    assert not guard.allows("POST", API + path + ";extra")
    root, _, name = path.rpartition("/")
    assert not guard.allows("POST", API + f"{root}/extra/{name}")
