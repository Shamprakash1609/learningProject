from datetime import date
from typing import Any

import streamlit as st
from api_client import ApiClient

from screens.common import api_call, metric_row, monday_of, project_label, show_table


def render_admin_page(
    client: ApiClient,
    user: dict[str, Any],
    page: str,
) -> None:
    if page == "User Management":
        _render_users(client, user["id"])
    elif page == "Project Management":
        _render_projects(client)
    elif page == "Missing Timesheets":
        _render_missing_timesheets(client)
    elif page == "Pending Approvals":
        _render_pending_approvals(client)


def _render_users(client: ApiClient, current_user_id: int) -> None:
    st.header("User Management")
    section = st.radio(
        "User management section",
        ["Users", "Create User", "Update / Status"],
        horizontal=True,
        label_visibility="collapsed",
        key="admin_user_section",
    )
    if section == "Users":
        users = api_call(client, "GET", "users/", params={"limit": 500})
        if users is None:
            return
        show_table(
            [
                {
                    "ID": item["id"],
                    "Name": item["name"],
                    "Email": item["email"],
                    "Role": item["role"],
                    "Active": item["is_active"],
                    "Project": (item.get("assignment") or {}).get("project_name"),
                    "Project type": (item.get("assignment") or {}).get("project_type"),
                    "SWON/WON": (item.get("assignment") or {}).get("swon_won_number"),
                    "Project manager": (item.get("assignment") or {}).get(
                        "project_manager_name"
                    ),
                }
                for item in users
            ]
        )
        return

    projects = api_call(
        client,
        "GET",
        "projects/",
        params={"limit": 500, "is_active": True},
    )
    if projects is None:
        return
    project_labels = [
        (
            f"{project['project_name']} · {project['project_type']} · "
            f"SWON/WON {project['swon_won_number']} · "
            f"{project['project_manager_name']} (#{project['id']})"
        )
        for project in projects
    ]

    if section == "Create User":
        selected_project = None
        with st.form("create_user"):
            name = st.text_input("Name")
            email = st.text_input("Email")
            password = st.text_input("Temporary password", type="password")
            role = st.selectbox(
                "Role",
                ["EMPLOYEE", "PROJECT_MANAGER", "ADMIN"],
            )
            if projects:
                selected_project_label = st.selectbox(
                    "Project assignment (required for employees)",
                    project_labels,
                    help=(
                        "The project's SWON/WON number, type, and manager are "
                        "stored with the employee assignment. This selection is "
                        "ignored for Project Manager and Admin roles."
                    ),
                )
                selected_project = projects[project_labels.index(selected_project_label)]
            else:
                st.info(
                    "Create an active project with an active project manager "
                    "before creating an employee."
                )
            submitted = st.form_submit_button("Create user", type="primary")
        if submitted:
            if role == "EMPLOYEE" and selected_project is None:
                st.error("Select an active project before creating an employee.")
                return
            payload: dict[str, Any] = {
                "name": name,
                "email": email,
                "password": password,
                "role": role,
            }
            if selected_project is not None:
                payload["project_id"] = selected_project["id"]
            result = api_call(
                client,
                "POST",
                "users/",
                json=payload,
            )
            if result:
                st.success(f"Created {result['name']} (#{result['id']}).")
                st.rerun()
        return

    users = api_call(client, "GET", "users/", params={"limit": 500})
    if users is None:
        return
    if not users:
        st.info("There are no users to update.")
        return
    labels = [f"{item['name']} · {item['email']} (#{item['id']})" for item in users]
    selected = st.selectbox("User", labels, key="user_to_update")
    user = users[labels.index(selected)]
    is_current_user = user["id"] == current_user_id
    assignment = user.get("assignment")
    if assignment:
        st.caption(
            f"Current assignment: {assignment['project_name']} · "
            f"{assignment['project_type']} · SWON/WON "
            f"{assignment['swon_won_number']} · "
            f"Manager: {assignment['project_manager_name']}"
        )
    project_ids = [project["id"] for project in projects]
    current_project_id = assignment.get("project_id") if assignment else None
    project_index = (
        project_ids.index(current_project_id)
        if current_project_id in project_ids
        else 0
    )
    if assignment and current_project_id not in project_ids:
        st.warning(
            "The current project is inactive. Select an active project to keep "
            "this user in the Employee role."
        )
    selected_project = None
    with st.form("update_user"):
        name = st.text_input("Name", value=user["name"])
        email = st.text_input("Email", value=user["email"])
        role = st.selectbox(
            "Role",
            ["EMPLOYEE", "PROJECT_MANAGER", "ADMIN"],
            index=["EMPLOYEE", "PROJECT_MANAGER", "ADMIN"].index(user["role"]),
        )
        if projects:
            selected_project_label = st.selectbox(
                "Project assignment (required for employees)",
                project_labels,
                index=project_index,
                help=(
                    "The project's SWON/WON number, type, and manager are "
                    "stored with the employee assignment. This selection is "
                    "ignored for Project Manager and Admin roles."
                ),
            )
            selected_project = projects[project_labels.index(selected_project_label)]
        else:
            st.info(
                "No active projects are available. Create an active project "
                "before assigning the Employee role."
            )
        new_password = st.text_input("New password (optional)", type="password")
        active = st.checkbox(
            "Account active",
            value=user["is_active"],
            disabled=is_current_user,
        )
        if is_current_user:
            st.caption("Administrators cannot deactivate their own account.")
        submitted = st.form_submit_button("Save user")
    if submitted:
        if role == "EMPLOYEE" and selected_project is None:
            st.error("Select an active project before assigning the Employee role.")
            return
        payload: dict[str, Any] = {
            "name": name,
            "email": email,
            "role": role,
            "is_active": active,
        }
        if role == "EMPLOYEE" and selected_project is not None:
            payload["project_id"] = selected_project["id"]
        if new_password:
            payload["password"] = new_password
        result = api_call(client, "PUT", f"users/{user['id']}", json=payload)
        if result:
            st.success(f"Updated {result['name']}.")
            st.rerun()
    activate_column, deactivate_column = st.columns(2)
    if not user["is_active"] and activate_column.button("Activate selected user"):
        result = api_call(client, "PATCH", f"users/{user['id']}/activate")
        if result:
            st.success(f"Activated {result['name']}.")
            st.rerun()
    if (
        user["is_active"]
        and not is_current_user
        and deactivate_column.button("Deactivate selected user")
    ):
        result = api_call(client, "PATCH", f"users/{user['id']}/deactivate")
        if result:
            st.success(f"Deactivated {result['name']}.")
            st.rerun()


def _render_projects(client: ApiClient) -> None:
    st.header("Project Management")
    tab_list, tab_create, tab_update = st.tabs(
        ["Projects", "Create Project", "Update / Deactivate"]
    )
    with tab_list:
        projects = api_call(client, "GET", "projects/", params={"limit": 500})
        if projects is None:
            return
        show_table(projects)

    users = api_call(
        client, "GET", "users/", params={"role": "PROJECT_MANAGER", "is_active": True}
    )
    if users is None:
        return
    managers = users
    with tab_create:
        if not managers:
            st.info("Create or activate a project manager before adding a project.")
        else:
            manager_labels = [
                f"{manager['name']} · {manager['email']} (#{manager['id']})"
                for manager in managers
            ]
            with st.form("create_project"):
                name = st.text_input("Project name")
                code = st.text_input("Project code")
                swon = st.text_input("SWON/WON number")
                project_type = st.selectbox(
                    "Project type",
                    ["Development", "Support", "Testing", "Other"],
                )
                description = st.text_area("Description")
                selected_manager = st.selectbox("Project manager", manager_labels)
                submitted = st.form_submit_button("Create project", type="primary")
            if submitted:
                manager = managers[manager_labels.index(selected_manager)]
                result = api_call(
                    client,
                    "POST",
                    "projects/",
                    json={
                        "project_name": name,
                        "project_code": code,
                        "swon_won_number": swon,
                        "project_type": project_type,
                        "description": description or None,
                        "project_manager_id": manager["id"],
                    },
                )
                if result:
                    st.success(
                        f"Created project {result['project_name']} (#{result['id']})."
                    )
                    st.rerun()

    with tab_update:
        projects = api_call(client, "GET", "projects/", params={"limit": 500})
        if projects is None:
            return
        if not projects:
            st.info("There are no projects to update.")
            return
        labels = [project_label(project) for project in projects]
        selected = st.selectbox("Project", labels)
        project = projects[labels.index(selected)]
        manager_labels = [
            f"{manager['name']} · {manager['email']} (#{manager['id']})"
            for manager in managers
        ]
        manager_ids = [manager["id"] for manager in managers]
        manager_index = (
            manager_ids.index(project["project_manager_id"])
            if project["project_manager_id"] in manager_ids
            else 0
        )
        with st.form("update_project"):
            name = st.text_input("Project name", value=project["project_name"])
            code = st.text_input("Project code", value=project["project_code"])
            swon = st.text_input("SWON/WON number", value=project["swon_won_number"])
            project_types = ["Development", "Support", "Testing", "Other"]
            project_type = st.selectbox(
                "Project type",
                project_types,
                index=project_types.index(project["project_type"]),
            )
            description = st.text_area(
                "Description", value=project.get("description") or ""
            )
            if managers:
                manager_label = st.selectbox(
                    "Project manager",
                    manager_labels,
                    index=manager_index,
                )
            else:
                manager_label = None
                st.warning("No active project managers are available.")
            active = st.checkbox("Project active", value=project["is_active"])
            submitted = st.form_submit_button("Save project")
        if submitted:
            payload: dict[str, Any] = {
                "project_name": name,
                "project_code": code,
                "swon_won_number": swon,
                "project_type": project_type,
                "description": description or None,
                "is_active": active,
            }
            if manager_label is not None:
                payload["project_manager_id"] = managers[
                    manager_labels.index(manager_label)
                ]["id"]
            result = api_call(client, "PUT", f"projects/{project['id']}", json=payload)
            if result:
                st.success(f"Updated {result['project_name']}.")
                st.rerun()
        if project["is_active"] and st.button("Deactivate selected project"):
            result = api_call(client, "PATCH", f"projects/{project['id']}/deactivate")
            if result:
                st.success(f"Deactivated {result['project_name']}.")
                st.rerun()
        st.subheader("Project team")
        employees = api_call(
            client,
            "GET",
            f"projects/{project['id']}/employees",
        )
        show_table(employees)


def _render_missing_timesheets(client: ApiClient) -> None:
    st.header("Organization Missing Timesheets")
    week_start = monday_of(
        st.date_input("Choose a date in the week", value=date.today())
    )
    result = api_call(
        client,
        "GET",
        "reports/admin/missing-timesheets",
        params={"week_start": week_start.isoformat()},
    )
    if result:
        metric_row(
            [
                ("Week", f"{result['week_start']} – {result['week_end']}"),
                ("Missing employees", result["missing_count"]),
            ]
        )
        show_table(result["missing_employees"])


def _render_pending_approvals(client: ApiClient) -> None:
    st.header("Organization Pending Approvals")
    result = api_call(client, "GET", "reports/admin/pending-approvals")
    if result:
        metric_row([("Pending entries", result["pending_count"])])
        show_table(result["entries"])
        if result["entries"]:
            selected_id = st.selectbox(
                "Inspect approval history",
                [entry["id"] for entry in result["entries"]],
            )
            detail = api_call(client, "GET", f"approvals/{selected_id}")
            if detail:
                st.subheader("Timesheet details")
                st.json(detail["timesheet"])
                st.subheader("Approval history")
                show_table(detail["approval_history"])
