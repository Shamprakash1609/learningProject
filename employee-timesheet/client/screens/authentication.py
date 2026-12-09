from typing import Any

import streamlit as st

from api_client import ApiClient, ApiError


def render_login_page(client: ApiClient) -> None:
    st.header("Login")
    with st.form("login_form"):
        email = st.text_input("Email", autocomplete="email", key="login_email")
        password = st.text_input("Password", type="password", autocomplete="current-password")
        submitted = st.form_submit_button("Login", type="primary")

    if submitted:
        try:
            result = client.request(
                "POST",
                "auth/login",
                authenticated=False,
                json={"email": email, "password": password},
            )
        except ApiError as exc:
            st.error(f"Could not sign in: {exc}")
            return

        st.session_state.access_token = result["access_token"]
        st.session_state.refresh_token = result["refresh_token"]
        st.session_state.user = result["user"]
        st.session_state.authenticated_api_base_url = client.base_url.rstrip("/")
        st.session_state.pop("active_page", None)
        st.rerun()


def render_reset_password_page(client: ApiClient, user: dict[str, Any]) -> None:
    st.header("Set a new password")
    st.caption(f"Account: {user['email']}")
    with st.form("reset_password_form"):
        new_password = st.text_input("New password", type="password")
        confirm_password = st.text_input("Confirm new password", type="password")
        submitted = st.form_submit_button("Set new password")

    if not submitted:
        return
    if new_password != confirm_password:
        st.error("The passwords do not match.")
        return
    if not 8 <= len(new_password) <= 128:
        st.error("Password must be between 8 and 128 characters.")
        return

    try:
        result = client.request(
            "POST",
            "auth/reset-password",
            json={"email": user["email"], "new_password": new_password},
        )
    except ApiError as exc:
        st.error(f"Could not update the password: {exc}")
        return
    client.clear_auth()
    st.session_state["password_notice"] = result.get(
        "message",
        "Password updated. Sign in with your new password.",
    )
    st.session_state.pop("active_page", None)
    st.rerun()
