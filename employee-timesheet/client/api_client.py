from __future__ import annotations

from collections.abc import Callable
from typing import Any
from urllib.parse import urljoin

import requests


class ApiError(Exception):
    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


class ApiClient:
    def __init__(
        self,
        base_url: str,
        session_state: Any,
        *,
        on_refresh_token: Callable[[str], None] | None = None,
        on_auth_cleared: Callable[[], None] | None = None,
    ):
        normalized_url = base_url.strip().rstrip("/") + "/"
        if not normalized_url.startswith(("http://", "https://")):
            raise ValueError("API URL must start with http:// or https://.")
        self.base_url = normalized_url
        self.state = session_state
        self.http = requests.Session()
        self.on_refresh_token = on_refresh_token
        self.on_auth_cleared = on_auth_cleared

    def request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json: dict[str, Any] | None = None,
        authenticated: bool = True,
    ) -> Any:
        response = self._send(
            method,
            path,
            params=params,
            json=json,
            authenticated=authenticated,
        )
        if response.status_code == 401 and authenticated:
            if self._refresh_access_token():
                response = self._send(
                    method,
                    path,
                    params=params,
                    json=json,
                    authenticated=True,
                )
                if response.status_code == 401:
                    self.clear_auth()
                    raise ApiError("Your session expired. Please sign in again.", 401)
            else:
                self.clear_auth()
                raise ApiError("Your session expired. Please sign in again.", 401)

        if not response.ok:
            raise ApiError(self._error_message(response), response.status_code)
        if response.status_code == 204:
            return None
        return response.json()

    def _send(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None,
        json: dict[str, Any] | None,
        authenticated: bool,
    ) -> requests.Response:
        headers: dict[str, str] = {}
        access_token = self.state.get("access_token")
        if authenticated and access_token:
            headers["Authorization"] = f"Bearer {access_token}"

        try:
            return self.http.request(
                method,
                urljoin(self.base_url, path.lstrip("/")),
                params=params,
                json=json,
                headers=headers,
                timeout=15,
            )
        except requests.RequestException as exc:
            raise ApiError(
                f"Could not reach the API at {self.base_url}. "
                "Check that the backend is running and the API URL is correct."
            ) from exc

    def _refresh_access_token(self) -> bool:
        refresh_token = self.state.get("refresh_token")
        if not refresh_token:
            return False

        try:
            response = self.http.post(
                urljoin(self.base_url, "auth/refresh"),
                json={"refresh_token": refresh_token},
                timeout=15,
            )
        except requests.RequestException as exc:
            self.clear_auth()
            raise ApiError(
                "Could not reach the API while refreshing your session."
            ) from exc

        if response.status_code == 401:
            return False
        if not response.ok:
            raise ApiError(self._error_message(response), response.status_code)

        try:
            token_data = response.json()
        except requests.exceptions.JSONDecodeError as exc:
            raise ApiError(
                "The API returned an invalid response while refreshing your session.",
                response.status_code,
            ) from exc
        if not isinstance(token_data, dict) or not all(
            key in token_data for key in ("access_token", "refresh_token", "user")
        ):
            raise ApiError(
                "The API returned incomplete token data while refreshing your session.",
                response.status_code,
            )
        self.state["access_token"] = token_data["access_token"]
        self.state["refresh_token"] = token_data["refresh_token"]
        self.state["user"] = token_data["user"]
        if self.on_refresh_token:
            self.on_refresh_token(token_data["refresh_token"])
        return True

    @staticmethod
    def _error_message(response: requests.Response) -> str:
        try:
            payload = response.json()
        except requests.exceptions.JSONDecodeError:
            return f"API request failed with HTTP {response.status_code}."

        detail = payload.get("detail", payload) if isinstance(payload, dict) else payload
        if isinstance(detail, str):
            return detail
        return str(detail)

    def clear_auth(self) -> None:
        for key in (
            "access_token",
            "refresh_token",
            "user",
            "authenticated_api_base_url",
        ):
            self.state.pop(key, None)
        if self.on_auth_cleared:
            self.on_auth_cleared()
