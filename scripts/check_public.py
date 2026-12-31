import httpx2

from app.config import settings

base = settings.mcp_url.rstrip("/")
address = f"{base}/mcp"
authkit = settings.authkit_domain.rstrip("/")
headers = {"Accept": "application/json, text/event-stream"}


def show(name, ok, detail=""):
    print("OK  " if ok else "FAIL", name, "" if ok else f"-> {detail}")


def ask(name, method, params):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    try:
        return httpx2.post(address, json=body, headers=headers, timeout=15)
    except httpx2.HTTPError as error:
        show(name, False, repr(error))


def read(name, url):
    try:
        answer = httpx2.get(url, timeout=15)
        answer.raise_for_status()
        return answer.json()
    except (httpx2.HTTPError, ValueError) as error:
        show(name, False, repr(error))
        return {}


print("Address for Claude and WorkOS:", address)
show("1. address is public https", base.startswith("https://"), base)

hello = {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "check", "version": "1"}}
if (r := ask("2. server answers", "initialize", hello)) is not None:
    show("2. server answers", r.status_code == 200, f"{r.status_code} {r.text[:150]}")

if (r := ask("3. login is asked", "tools/call", {"name": "list_my_bookings", "arguments": {}})) is not None:
    pointer = r.headers.get("www-authenticate", "")
    show("3. login is asked", r.status_code == 401 and base in pointer, f"{r.status_code} {pointer}")

data = read("4. address in login info", f"{base}/.well-known/oauth-protected-resource/mcp")
show("4. address in login info", data.get("resource") == address, data.get("resource"))
servers = [str(s).rstrip("/") for s in data.get("authorization_servers", [])]
show("5. login server is WorkOS", servers == [authkit], servers)

info = read("6. WorkOS answers", f"{authkit}/.well-known/oauth-authorization-server")
show("6. CIMD is on", info.get("client_id_metadata_document_supported") is True, "turn on CIMD in WorkOS")
methods = info.get("token_endpoint_auth_methods_supported", [])
show("7. login without a secret is allowed", "none" in methods, methods)
show("8. PKCE is on", "S256" in info.get("code_challenge_methods_supported", []), "S256 is missing")