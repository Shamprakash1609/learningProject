from api_client import ApiClient, ApiError


class FakeResponse:
    def __init__(self, status_code: int, payload: dict):
        self.status_code = status_code
        self.ok = 200 <= status_code < 300
        self.payload = payload

    def json(self):
        return self.payload


class FakeHttp:
    def __init__(self, request_responses, refresh_response):
        self.request_responses = iter(request_responses)
        self.refresh_response = refresh_response
        self.request_calls = []
        self.refresh_calls = []

    def request(self, *args, **kwargs):
        self.request_calls.append((args, kwargs))
        return next(self.request_responses)

    def post(self, *args, **kwargs):
        self.refresh_calls.append((args, kwargs))
        return self.refresh_response


def test_retries_once_with_rotated_access_token_after_401(monkeypatch):
    http = FakeHttp(
        [
            FakeResponse(401, {"detail": "Expired"}),
            FakeResponse(200, {"ok": True}),
        ],
        FakeResponse(
            200,
            {
                "access_token": "new-access",
                "refresh_token": "new-refresh",
                "user": {"id": 7, "role": "EMPLOYEE"},
            },
        ),
    )
    monkeypatch.setattr("api_client.requests.Session", lambda: http)
    state = {"access_token": "old-access", "refresh_token": "old-refresh"}
    persisted_refresh_tokens = []
    client = ApiClient(
        "http://localhost:8000/api/v1",
        state,
        on_refresh_token=persisted_refresh_tokens.append,
    )

    result = client.request("GET", "auth/profile")

    assert result == {"ok": True}
    assert http.request_calls[0][1]["headers"]["Authorization"] == "Bearer old-access"
    assert http.request_calls[1][1]["headers"]["Authorization"] == "Bearer new-access"
    assert http.refresh_calls[0][1]["json"] == {"refresh_token": "old-refresh"}
    assert state["refresh_token"] == "new-refresh"
    assert state["user"]["id"] == 7
    assert persisted_refresh_tokens == ["new-refresh"]


def test_clears_session_when_refresh_token_is_rejected(monkeypatch):
    http = FakeHttp(
        [FakeResponse(401, {"detail": "Expired"})],
        FakeResponse(401, {"detail": "Invalid refresh token"}),
    )
    monkeypatch.setattr("api_client.requests.Session", lambda: http)
    state = {
        "access_token": "old-access",
        "refresh_token": "old-refresh",
        "user": {"id": 7},
    }
    cleared = []
    client = ApiClient(
        "http://localhost:8000/api/v1",
        state,
        on_auth_cleared=lambda: cleared.append(True),
    )

    try:
        client.request("GET", "auth/profile")
    except ApiError as exc:
        assert exc.status_code == 401
        assert "sign in again" in str(exc)
    else:
        raise AssertionError("Expected an expired-session error.")

    assert state == {}
    assert cleared == [True]
