from datetime import date
from typing import Any

import streamlit as st

from api_client import ApiClient
from screens.common import (
    api_call,
    managed_projects,
    metric_row,
    monday_of,
    project_label,
    project_options,
    show_table,
)
from screens.employee import render_employee_dashboard


def render_manager_overview(client: ApiClient, user: dict[str, Any]) -> None:
    st.header("Project Manager Overview")
    projects = api_call(client, "GET", "projects/", params={"limit": 500})
    report = api_call(client, "GET", "reports/manager/project-summary")
    pending = api_call(client, "GET", "reports/manager/pending-approvals")
    week_start = monday_of(date.today())
    missing = api_call(
        client,
        "GET",
        "reports/manager/missing-timesheets",
        params={"week_start": week_start.isoformat()},
    )
    if projects is None or report is None or pending is None or missing is None:
        return
    own_projects = managed_projects(projects, user["id"])
    metric_row(
        [
            ("Assigned projects", len(own_projects)),
            ("Pending approvals", pending["pending_count"]),
            ("Missing submissions", missing["missing_count"]),
            ("Team hours", report["total_hours"]),
        ]
    )
    if report:
        st.subheader("Project summaries")
        show_table(report["project_summaries"])
        st.subheader("Employee hours")
        show_table(report["employee_hours"])
    st.caption(f"Signed in as {user['name']}.")


def render_manager_pending(client: ApiClient, user: dict[str, Any]) -> None:
    st.header("Timesheets Awaiting Your Approval")
    pending = api_call(client, "GET", "approvals/pending")
    if pending is None:
        return
    show_table(pending)
    if not pending:
        return

    selected_id = st.selectbox("Timesheet entry", [entry["id"] for entry in pending])
    detail = api_call(client, "GET", f"approvals/{selected_id}")
    if detail is None:
        return
    if detail["timesheet"]["status"] != "SUBMITTED":
        st.info("This entry is no longer awaiting approval.")
        return
    timesheet = detail["timesheet"]
    employee = api_call(client, "GET", f"users/{timesheet['employee_id']}")
    project = api_call(client, "GET", f"projects/{timesheet['project_id']}")
    if employee is None or project is None:
        return
    st.subheader(f"{employee['name']} · {project['project_name']}")
    st.json(detail["timesheet"])
    st.subheader("Previous approval actions")
    show_table(detail["approval_history"])

    with st.form("approval_action"):
        comments = st.text_area("Comments (required when rejecting)")
        approve = st.form_submit_button("Approve")
        reject = st.form_submit_button("Reject")
    if reject:
        if not comments.strip():
            st.error("A comment is required to reject a timesheet.")
            return
        result = api_call(
            client,
            "POST",
            f"approvals/{selected_id}/reject",
            json={"comments": comments.strip()},
        )
        if result:
            st.success(result["message"])
            st.rerun()
    elif approve:
        result = api_call(
            client,
            "POST",
            f"approvals/{selected_id}/approve",
            json={"comments": comments.strip()} if comments.strip() else {},
        )
        if result:
            st.success(result["message"])
            st.rerun()


def render_manager_dashboard(client: ApiClient, user: dict[str, Any]) -> None:
    st.header("Manager Dashboard")
    pending = api_call(client, "GET", "reports/manager/pending-approvals")
    projects = api_call(client, "GET", "reports/manager/project-summary")
    missing = api_call(
        client,
        "GET",
        "reports/manager/missing-timesheets",
        params={"week_start": monday_of(date.today()).isoformat()},
    )
    if pending is None or projects is None or missing is None:
        return
    metric_row(
        [
            ("Pending approvals", pending["pending_count"]),
            ("Missing submissions", missing["missing_count"]),
            ("Team hours", projects["total_hours"]),
        ]
    )
    render_manager_pending(client, user)


def render_manager_projects(client: ApiClient, user: dict[str, Any]) -> None:
    st.header("Project & Team")
    projects = project_options(client)
    if projects is None:
        return
    projects = managed_projects(projects, user["id"])
    if not projects:
        st.info("No projects are assigned to this manager.")
        return
    names = [project_label(project) for project in projects]
    selected_name = st.selectbox("Project", names)
    project = projects[names.index(selected_name)]
    details = api_call(client, "GET", f"projects/{project['id']}")
    if details:
        st.subheader("Project details")
        st.json(details)
    employees = api_call(client, "GET", f"projects/{project['id']}/employees")
    if employees is not None:
        st.subheader("Project team")
        show_table(employees)


def render_manager_missing(client: ApiClient, user: dict[str, Any]) -> None:
    st.header("Missing Timesheets")
    week_start = monday_of(st.date_input("Choose a date in the week", value=date.today()))
    result = api_call(
        client,
        "GET",
        "reports/manager/missing-timesheets",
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


def render_manager_reports(client: ApiClient, user: dict[str, Any]) -> None:
    st.header("Project Reports")
    projects = project_options(client)
    if projects is None:
        return
    projects = managed_projects(projects, user["id"])
    options = ["All managed projects"] + [project_label(project) for project in projects]
    selected = st.selectbox("Project filter", options)
    params = {}
    if selected != options[0]:
        params["project_id"] = projects[options.index(selected) - 1]["id"]
    summary = api_call(client, "GET", "reports/manager/project-summary", params=params)
    pending = api_call(client, "GET", "reports/manager/pending-approvals", params=params)
    if summary:
        metric_row(
            [
                ("Total hours", summary["total_hours"]),
                ("Billable hours", summary["billable_hours"]),
                ("Pending entries", summary["pending_count"]),
                ("Rejected entries", summary["rejected_count"]),
            ]
        )
        st.subheader("Project summaries")
        show_table(summary["project_summaries"])
        st.subheader("Employee hours")
        show_table(summary["employee_hours"])
    if pending:
        st.subheader(f"Pending approvals ({pending['pending_count']})")
        show_table(pending["entries"])


def render_manager_my_timesheets(client: ApiClient, user: dict[str, Any]) -> None:
    render_employee_dashboard(client, user)
