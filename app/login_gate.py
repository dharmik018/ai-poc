import json

from fastmcp.server.auth.middleware import RequireAuthMiddleware
from mcp.server.auth.middleware.bearer_auth import AuthenticatedUser
from starlette.requests import Request
from starlette.responses import PlainTextResponse

PUBLIC_TOOLS = {"list_events", "get_event", "list_free_seats"}
MAX_BODY = 1_000_000


def needs_login(body: bytes) -> bool:
    """True if the request calls a tool that is not public."""
    try:
        data = json.loads(body or b"{}")
    except ValueError:
        return True
    for message in data if isinstance(data, list) else [data]:
        if not isinstance(message, dict):
            return True
        if message.get("method") == "tools/call":
            params = message.get("params")
            name = params.get("name") if isinstance(params, dict) else None
            if not isinstance(name, str) or name not in PUBLIC_TOOLS:
                return True
    return False


class LoginGate:
    """Let everyone use the public tools. Answer 401 for all other tools without a login."""

    def __init__(self, app, metadata_url: str):
        self.app = app
        self.ask_for_login = RequireAuthMiddleware(app, [], metadata_url)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["path"] != "/mcp" or isinstance(scope.get("user"), AuthenticatedUser):
            return await self.app(scope, receive, send)

        request = Request(scope, receive)
        if "authorization" in request.headers:  # a wrong or old token
            return await self.ask_for_login(scope, receive, send)

        body = b""
        async for chunk in request.stream():
            body += chunk
            if len(body) > MAX_BODY:
                return await PlainTextResponse("Too large", 413)(scope, receive, send)
        if needs_login(body):
            return await self.ask_for_login(scope, receive, send)

        sent = False

        async def send_body_again():
            nonlocal sent
            if sent:
                return await receive()
            sent = True
            return {"type": "http.request", "body": body, "more_body": False}

        await self.app(scope, send_body_again, send)