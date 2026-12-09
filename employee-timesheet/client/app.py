import os
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv
from streamlit_local_storage import LocalStorage

from api_client import ApiClient, ApiError
from screens.admin import render_admin_page
from screens.authentication import render_login_page, render_reset_password_page
from screens.employee import render_employee_dashboard, render_employee_history
from screens.manager import (
    render_manager_dashboard,
    render_manager_my_timesheets,
    render_manager_projects,
    render_manager_reports,
)
from screens.profile import render_profile_page

load_dotenv(Path(__file__).with_name(".env"))

st.set_page_config(
    page_title="Timesheet",
    page_icon="⏱️",
    layout="wide",
    initial_sidebar_state="collapsed",
)

REFRESH_TOKEN_STORAGE_KEY = "employee_timesheet_refresh_token"
browser_storage = LocalStorage(key="employee_timesheet_storage_init")


def persist_refresh_token(refresh_token: str) -> None:
    if browser_storage.getItem(REFRESH_TOKEN_STORAGE_KEY) != refresh_token:
        browser_storage.setItem(
            REFRESH_TOKEN_STORAGE_KEY,
            refresh_token,
            key="persist_employee_timesheet_refresh",
        )


def clear_persisted_refresh_token(component_key: str) -> None:
    browser_storage.eraseItem(REFRESH_TOKEN_STORAGE_KEY, key=component_key)
    browser_storage.storedItems.pop(REFRESH_TOKEN_STORAGE_KEY, None)


def on_auth_cleared() -> None:
    clear_persisted_refresh_token("erase_employee_timesheet_refresh")


api_base_url = (
    os.getenv("EMPLOYEE_TIMESHEET_API_URL", "").strip()
    or "http://127.0.0.1:8000/api/v1"
)

st.title("Timesheet ⏱️")

try:
    api = ApiClient(
        api_base_url,
        st.session_state,
        on_refresh_token=persist_refresh_token,
        on_auth_cleared=on_auth_cleared,
    )
except ValueError as exc:
    st.error(str(exc))
    st.stop()

if st.session_state.pop("logout_storage_cleanup_pending", False):
    clear_persisted_refresh_token("erase_employee_timesheet_refresh_after_logout")

password_notice = st.session_state.pop("password_notice", None)
if password_notice:
    clear_persisted_refresh_token("erase_employee_timesheet_refresh_after_password")
    st.query_params.clear()

user = st.session_state.get("user")
restore_error = None
expired_session_notice = st.session_state.pop("expired_session_notice", None)
if not user and not password_notice:
    stored_refresh_token = browser_storage.getItem(REFRESH_TOKEN_STORAGE_KEY)
    if stored_refresh_token:
        try:
            token_data = api.request(
                "POST",
                "auth/refresh",
                authenticated=False,
                json={"refresh_token": stored_refresh_token},
            )
        except ApiError as exc:
            if exc.status_code == 401:
                api.clear_auth()
                st.query_params.clear()
                expired_session_notice = "Your session expired. Please sign in again."
            else:
                restore_error = exc
        else:
            if not isinstance(token_data, dict) or not all(
                key in token_data
                for key in ("access_token", "refresh_token", "user")
            ):
                restore_error = ApiError(
                    "The API returned incomplete token data while restoring your session."
                )
            else:
                st.session_state["access_token"] = token_data["access_token"]
                st.session_state["refresh_token"] = token_data["refresh_token"]
                st.session_state["user"] = token_data["user"]
                st.session_state["authenticated_api_base_url"] = (
                    api.base_url.rstrip("/")
                )
                persist_refresh_token(token_data["refresh_token"])
                user = token_data["user"]

if user and st.session_state.get("refresh_token"):
    persist_refresh_token(st.session_state["refresh_token"])

authenticated_api_url = st.session_state.get("authenticated_api_base_url")
if user and authenticated_api_url and authenticated_api_url != api.base_url.rstrip("/"):
    api.clear_auth()
    st.info("The API connection changed. Please sign in again.")
    st.stop()

if not user:
    if restore_error:
        st.error(f"Could not restore your session: {restore_error}")
    if expired_session_notice:
        st.info(expired_session_notice)
    if password_notice:
        st.success(password_notice)
    render_login_page(api)
    st.stop()


def log_out() -> None:
    try:
        api.request("POST", "auth/logout")
    except ApiError as exc:
        st.error(f"Could not confirm logout with the API: {exc}")
    finally:
        api.clear_auth()
        for key in (
            "active_page",
            "calendar_month",
            "selected_work_date",
            "timesheet_notice",
        ):
            st.session_state.pop(key, None)
        st.session_state["logout_storage_cleanup_pending"] = True
        st.query_params.clear()
    st.rerun()


role = user["role"]
if role == "EMPLOYEE":
    pages = {
        "Dashboard": render_employee_dashboard,
        "History": render_employee_history,
    }
elif role == "PROJECT_MANAGER":
    pages = {
        "Dashboard": render_manager_dashboard,
        "My Timesheet": render_manager_my_timesheets,
        "Projects & Team": render_manager_projects,
        "Project Reports": render_manager_reports,
    }
elif role == "ADMIN":
    pages = {
        "Users": lambda client, current_user: render_admin_page(
            client, current_user, "User Management"
        ),
        "Projects": lambda client, current_user: render_admin_page(
            client, current_user, "Project Management"
        ),
        "Missing Timesheets": lambda client, current_user: render_admin_page(
            client, current_user, "Missing Timesheets"
        ),
        "Pending Approvals": lambda client, current_user: render_admin_page(
            client, current_user, "Pending Approvals"
        ),
    }
else:
    api.clear_auth()
    st.error("Your account has an unsupported role. Please sign in again.")
    st.stop()

pages["Set new password"] = render_reset_password_page
pages["Profile"] = lambda client, _: render_profile_page(client)

persisted_page = st.query_params.get("page")
if st.session_state.get("active_page") not in pages:
    st.session_state.pop("active_page", None)
if "active_page" not in st.session_state and persisted_page in pages:
    st.session_state["active_page"] = persisted_page

user_column, menu_column = st.columns([8, 1])
with menu_column:
    with st.popover("☰ Menu"):
        selected_page = st.radio(
            "Navigation",
            list(pages),
            key="active_page",
            label_visibility="collapsed",
        )
        st.divider()
        if st.button("Log out", width="stretch"):
            log_out()

user_column.caption(f"Signed in as **{user['name']}** · {user['role']}")

if st.query_params.get("page") != selected_page:
    st.query_params["page"] = selected_page

try:
    if selected_page == "Profile":
        render_profile_page(api)
    elif selected_page == "Set new password":
        render_reset_password_page(api, user)
    else:
        pages[selected_page](api, user)
except ApiError as exc:
    st.error(f"API error{f' ({exc.status_code})' if exc.status_code else ''}: {exc}")
