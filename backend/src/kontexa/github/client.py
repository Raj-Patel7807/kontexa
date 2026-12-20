"""Small typed client for the parts of the GitHub REST API the product uses."""

import asyncio
import re
from typing import Any

import httpx

from kontexa.core.config import Settings
from kontexa.core.exceptions import KontexaError, ResourceNotFoundError, ValidationError

# Neither part may consist of dots only, because "../x" would address another API path.
FULL_NAME = re.compile(r"(?!\.+/)[A-Za-z0-9_.-]+/(?!\.+$)[A-Za-z0-9_.-]+")
MAX_DIFF_BYTES = 2_000_000


class GitHubError(KontexaError):
    """GitHub refused or failed a request."""

    def __init__(self, message: str, code: str = "GITHUB_ERROR", status_code: int = 502) -> None:
        super().__init__(message, code=code, status_code=status_code)


class GitHubClient:
    """Calls GitHub as the connected account, or anonymously for public repositories."""

    def __init__(
        self,
        settings: Settings,
        token: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._token = token
        self._base = settings.github_api_base.rstrip("/")
        self._transport = transport

    @property
    def authenticated(self) -> bool:
        return self._token is not None

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json: dict[str, Any] | None = None,
        accept: str = "application/vnd.github+json",
    ) -> httpx.Response:
        headers = {"Accept": accept, "X-GitHub-Api-Version": "2022-11-28"}
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        async with httpx.AsyncClient(
            base_url=self._base, timeout=30.0, headers=headers, transport=self._transport
        ) as client:
            for attempt in range(3):
                try:
                    response = await client.request(method, path, params=params, json=json)
                except httpx.HTTPError as exc:
                    # Only reads are repeated: a write may have been applied before the failure.
                    if method != "GET" or attempt == 2:
                        raise GitHubError(f"GitHub is unreachable ({type(exc).__name__}).") from exc
                else:
                    if response.status_code < 500 or method != "GET" or attempt == 2:
                        break
                await asyncio.sleep(0.5 * 2**attempt)
        self._raise_for_status(response)
        return response

    def _raise_for_status(self, response: httpx.Response) -> None:
        status = response.status_code
        if status < 400:
            return
        if status == 401:
            raise GitHubError(
                "GitHub rejected the stored credentials. Reconnect GitHub in Settings.",
                code="GITHUB_UNAUTHORIZED",
                status_code=409,
            )
        if status == 429 or (
            status == 403 and response.headers.get("x-ratelimit-remaining") == "0"
        ):
            hint = "" if self._token else " Connect GitHub in Settings for a higher limit."
            raise GitHubError(
                f"The GitHub API rate limit is used up.{hint}",
                code="GITHUB_RATE_LIMITED",
                status_code=429,
            )
        if status == 403:
            raise GitHubError(
                "The connected GitHub account is not allowed to do this.",
                code="GITHUB_FORBIDDEN",
                status_code=403,
            )
        if status == 404:
            raise ResourceNotFoundError(
                "Not found on GitHub, or the connected account cannot access it."
            )
        if status == 422:
            body = response.json()
            details = "; ".join(
                str(e.get("message") or e) if isinstance(e, dict) else str(e)
                for e in body.get("errors", [])
            )
            raise ValidationError(
                f"GitHub rejected the request: {details or body.get('message', 'invalid')}"
            )
        raise GitHubError(f"GitHub returned HTTP {status}.")

    async def _json(self, method: str, path: str, **kwargs: Any) -> Any:
        return (await self._request(method, path, **kwargs)).json()

    async def get_user(self) -> dict[str, Any]:
        return dict(await self._json("GET", "/user"))

    async def list_repositories(self, page: int = 1) -> list[dict[str, Any]]:
        params = {"per_page": 100, "sort": "pushed", "page": page}
        return list(await self._json("GET", "/user/repos", params=params))

    async def get_repository(self, full_name: str) -> dict[str, Any]:
        if not FULL_NAME.fullmatch(full_name):
            raise ValidationError("Use the form owner/repository.")
        return dict(await self._json("GET", f"/repos/{full_name}"))

    async def list_branches(self, full_name: str) -> list[str]:
        data = await self._json("GET", f"/repos/{full_name}/branches", params={"per_page": 100})
        return [str(branch["name"]) for branch in data]

    async def list_commits(self, full_name: str, branch: str) -> list[dict[str, Any]]:
        params = {"sha": branch, "per_page": 30}
        return list(await self._json("GET", f"/repos/{full_name}/commits", params=params))

    async def list_pulls(self, full_name: str) -> list[dict[str, Any]]:
        params = {"state": "open", "per_page": 50}
        return list(await self._json("GET", f"/repos/{full_name}/pulls", params=params))

    async def get_pull(self, full_name: str, number: int) -> dict[str, Any]:
        return dict(await self._json("GET", f"/repos/{full_name}/pulls/{number}"))

    async def get_diff(self, full_name: str, *, pull: int | None = None, commit: str = "") -> str:
        """Unified diff of a pull request or a single commit."""
        path = f"pulls/{pull}" if pull is not None else f"commits/{commit}"
        response = await self._request(
            "GET", f"/repos/{full_name}/{path}", accept="application/vnd.github.diff"
        )
        if len(response.content) > MAX_DIFF_BYTES:
            raise ValidationError("This change is too large to review (over 2 MB of diff).")
        return response.text

    async def get_file(self, full_name: str, path: str, ref: str) -> str:
        response = await self._request(
            "GET",
            f"/repos/{full_name}/contents/{path}",
            params={"ref": ref},
            accept="application/vnd.github.raw+json",
        )
        return response.text

    async def list_issues(self, full_name: str) -> list[dict[str, Any]]:
        params = {"state": "open", "per_page": 50}
        issues = await self._json("GET", f"/repos/{full_name}/issues", params=params)
        return [issue for issue in issues if "pull_request" not in issue]

    async def get_issue(self, full_name: str, number: int) -> dict[str, Any]:
        return dict(await self._json("GET", f"/repos/{full_name}/issues/{number}"))

    async def create_issue(self, full_name: str, title: str, body: str) -> dict[str, Any]:
        payload = {"title": title, "body": body}
        return dict(await self._json("POST", f"/repos/{full_name}/issues", json=payload))

    async def create_draft_pull(
        self, full_name: str, *, title: str, body: str, head: str, base: str
    ) -> dict[str, Any]:
        payload = {"title": title, "body": body, "head": head, "base": base, "draft": True}
        return dict(await self._json("POST", f"/repos/{full_name}/pulls", json=payload))

    async def find_pull_by_head(self, full_name: str, head: str) -> dict[str, Any] | None:
        owner = full_name.split("/")[0]
        params = {"head": f"{owner}:{head}", "state": "all"}
        pulls = await self._json("GET", f"/repos/{full_name}/pulls", params=params)
        return dict(pulls[0]) if pulls else None

    async def create_review(
        self, full_name: str, number: int, *, commit: str, body: str, comments: list[dict]
    ) -> dict[str, Any]:
        """Post a review as a comment; it never approves or blocks the pull request."""
        payload = {"commit_id": commit, "body": body, "event": "COMMENT", "comments": comments}
        return dict(
            await self._json("POST", f"/repos/{full_name}/pulls/{number}/reviews", json=payload)
        )
