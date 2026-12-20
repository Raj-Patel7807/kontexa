"""Sign-in, tenant isolation and roles."""

import pytest

from tests.integration.conftest import Platform

ADMIN_ONLY = [
    ("PATCH", "", {"branch": "main"}),
    ("DELETE", "", None),
]


async def test_other_workspaces_are_invisible(platform: Platform) -> None:
    repo = await platform.add_repository()
    foreign = platform.workspace
    await platform.sign_up("stranger@example.com")
    for path in ("/repositories", "/tasks", "/overview", "/usage", "/events", repo):
        url = f"/api/v1/workspaces/{foreign}{path}"
        assert (await platform.client.get(url)).status_code in (403, 404), path
    # The id of a foreign repository does not work inside one's own workspace either.
    for path in ("", "/files", "/conversations", "/analyses?kind=bugs", "/memories"):
        await platform.call("GET", f"{repo}{path}", 404)


async def test_signed_out_requests_are_rejected(platform: Platform) -> None:
    platform.client.cookies.clear()
    await platform.call("GET", "/repositories", 401)


async def test_mutations_need_a_csrf_token(platform: Platform) -> None:
    platform.headers = {}
    await platform.call("POST", "/repositories", 403, json={"full_name": "octo/calc"})


@pytest.mark.parametrize("role", ["viewer", "member"])
async def test_roles_limit_what_members_can_do(platform: Platform, role: str) -> None:
    repo = await platform.add_repository()
    workspace, owner = platform.workspace, platform.email
    await platform.sign_up("colleague@example.com")
    await platform.sign_in(owner)
    await platform.call(
        "POST", "/members", 201, json={"email": "colleague@example.com", "role": role}
    )
    await platform.sign_in("colleague@example.com")
    platform.workspace = workspace

    await platform.call("GET", f"{repo}/files")
    for method, path, body in ADMIN_ONLY:
        await platform.call(method, f"{repo}{path}", 403, json=body)
    allowed = role == "member"
    await platform.call("POST", f"{repo}/sync", 200 if allowed else 403)
    await platform.call(
        "POST",
        f"{repo}/memories",
        201 if allowed else 403,
        json={"kind": "rule", "content": "Use Decimal for money."},
    )


async def test_github_sign_in_creates_an_account_with_a_workspace(platform: Platform) -> None:
    client = platform.client
    client.cookies.clear()
    start = (await client.get("/api/v1/auth/github/init")).json()["authorization_url"]
    assert "code_challenge_method=S256" in start
    state = start.split("state=")[1].split("&")[0]

    forged = await client.post(
        "/api/v1/auth/github/callback", params={"code": "x", "state": "forged"}
    )
    assert forged.status_code == 401
    start = (await client.get("/api/v1/auth/github/init")).json()["authorization_url"]
    state = start.split("state=")[1].split("&")[0]
    session = await client.post(
        "/api/v1/auth/github/callback", params={"code": "x", "state": state}
    )
    assert session.status_code == 200, session.text
    me = (await client.get("/api/v1/auth/me")).json()
    assert me["email"] == "octo@example.com"
    assert len(me["workspaces"]) == 1


async def test_github_sign_in_needs_a_verified_email(platform: Platform) -> None:
    platform.github.emails[0]["verified"] = False
    client = platform.client
    start = (await client.get("/api/v1/auth/github/init")).json()["authorization_url"]
    state = start.split("state=")[1].split("&")[0]
    response = await client.post(
        "/api/v1/auth/github/callback", params={"code": "x", "state": state}
    )
    assert response.status_code == 401


async def test_the_last_owner_cannot_leave(platform: Platform) -> None:
    me = (await platform.client.get("/api/v1/auth/me")).json()
    await platform.call("DELETE", f"/members/{me['id']}", 409)
