import calendar
import math
from datetime import date
from typing import Any

import streamlit as st

from api_client import ApiClient
from screens.common import (
    MAX_DAILY_HOURS,
    api_call,
    hours_on_date,
    managed_projects,
    monday_of,
    project_label,
    project_options,
    week_submission_issue,
)


def _shift_month(value: date, offset: int) -> date:
    month_index = value.year * 12 + value.month - 1 + offset
    year, month = divmod(month_index, 12)
    return date(year, month + 1, 1)


def _render_calendar(month: date, entries: list[dict[str, Any]]) -> None:
    entries_by_date: dict[str, list[dict[str, Any]]] = {}
    for entry in entries:
        entries_by_date.setdefault(entry["work_date"], []).append(entry)

    weekdays = st.columns(7)
    for column, weekday in zip(weekdays, ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")):
        column.caption(weekday)

    selected_date = st.session_state.selected_work_date
    for week in calendar.Calendar(firstweekday=0).monthdayscalendar(month.year, month.month):
        columns = st.columns(7)
        for column, day in zip(columns, week):
            if not day:
                column.empty()
                continue
            work_date = date(month.year, month.month, day)
            day_entries = entries_by_date.get(work_date.isoformat(), [])
            day_hours = sum(float(entry["worked_hours"]) for entry in day_entries)
            statuses = {entry["status"] for entry in day_entries}
            marker = (
                " ⚠️"
                if "REJECTED" in statuses
                else " ✓"
                if "APPROVED" in statuses
                else " ✎"
                if "DRAFT" in statuses
                else " •"
                if "SUBMITTED" in statuses
                else ""
            )
            label = f"{day}\n{day_hours:g}h{marker}" if day_entries else str(day)
            button_type = "primary" if work_date == selected_date else "secondary"
            if column.button(
                label,
                key=f"calendar-{work_date.isoformat()}",
                type=button_type,
                width="stretch",
            ):
                st.session_state.selected_work_date = work_date
                st.rerun()


def _render_day_entries(
    client: ApiClient,
    selected_date: date,
    entries: list[dict[str, Any]],
    projects: list[dict[str, Any]],
    user: dict[str, Any],
) -> None:
    st.subheader(selected_date.strftime("%A, %B %d, %Y"))
    day_entries = [
        entry for entry in entries if entry["work_date"] == selected_date.isoformat()
    ]
    hours_today = hours_on_date(day_entries, selected_date)
    remaining_hours = MAX_DAILY_HOURS - hours_today
    st.metric("Hours entered", f"{hours_today:g} / {MAX_DAILY_HOURS:g}")

    project_names = {project["id"]: project["project_name"] for project in projects}
    if day_entries:
        st.dataframe(
            [
                {
                    "Project": project_names.get(entry["project_id"], "Unavailable project"),
                    "Task": entry["task"],
                    "Hours": entry["worked_hours"],
                    "Status": entry["status"],
                    "Billable": entry["is_billable"],
                }
                for entry in day_entries
            ],
            width="stretch",
            hide_index=True,
        )

    is_employee = user["role"] == "EMPLOYEE"
    if not projects:
        if is_employee:
            st.info("No active project is assigned to your account. Ask an Admin for help.")
        else:
            st.info("There are no active projects available for your account.")
    elif remaining_hours < 0.01:
        st.warning("The 24-hour daily limit has been reached.")
    elif is_employee:
        project = projects[0]
        st.caption(
            f"Assigned project: {project['project_name']} · "
            f"{project['project_type']} · SWON/WON {project['swon_won_number']} · "
            f"Manager: {project['project_manager_name']}"
        )
        with st.form("daily_timesheet_form"):
            hours_text = st.text_input(
                "Hours for this day",
                value="",
                placeholder="Enter hours, for example 7.5",
            )
            save_entry = st.form_submit_button("Save hours", type="primary")

        if save_entry:
            try:
                hours = float(hours_text)
            except ValueError:
                st.error("Enter the number of hours you worked.")
                return
            if not math.isfinite(hours) or hours <= 0 or hours > remaining_hours:
                st.error(
                    f"Enter more than 0 and no more than {remaining_hours:g} hours."
                )
                return
            result = api_call(
                client,
                "POST",
                "timesheets/daily",
                params={"work_date": selected_date.isoformat()},
                json={"worked_hours": hours},
            )
            if result:
                st.session_state.timesheet_notice = f"Saved {hours:g} hours as a draft."
                st.rerun()
    else:
        project_names = [project_label(project) for project in projects]
        project_name = st.selectbox("Project", project_names, key="daily_project")
        project = projects[project_names.index(project_name)]
        st.caption(
            f"Project code: {project['project_code']} · "
            f"SWON/WON: {project['swon_won_number']}"
        )

        with st.form("daily_timesheet_form"):
            task = st.text_input("What did you work on?")
            hours_text = st.text_input(
                "Hours for this entry",
                value="",
                placeholder="Enter hours, for example 7.5",
            )
            billable = st.checkbox("Billable", value=True)
            comments = st.text_area("Comments (optional)")
            save_entry = st.form_submit_button("Save hours", type="primary")

        if save_entry:
            if len(task.strip()) < 2:
                st.error("Please enter a task description with at least 2 characters.")
                return
            try:
                hours = float(hours_text)
            except ValueError:
                st.error("Enter the number of hours you worked.")
                return
            if not math.isfinite(hours) or hours <= 0 or hours > remaining_hours:
                st.error(
                    f"Enter more than 0 and no more than {remaining_hours:g} hours."
                )
                return
            result = api_call(
                client,
                "POST",
                "timesheets/",
                json={
                    "project_id": project["id"],
                    "work_date": selected_date.isoformat(),
                    "swon_won_number": project["swon_won_number"],
                    "is_billable": billable,
                    "task": task.strip(),
                    "worked_hours": hours,
                    "comments": comments or None,
                },
            )
            if result:
                st.session_state.timesheet_notice = f"Saved {hours:g} hours as a draft."
                st.rerun()

    editable = [
        entry
        for entry in day_entries
        if entry["status"] in {"DRAFT", "REJECTED"}
    ]
    if editable:
        with st.expander("Edit or delete a draft/rejected entry"):
            selected_id = st.selectbox(
                "Entry",
                [entry["id"] for entry in editable],
                key="editable_entry",
            )
            entry = next(item for item in editable if item["id"] == selected_id)
            if not projects:
                st.info("An active project is required to edit this entry.")
                return
            project_names = [project_label(project) for project in projects]
            project_index = next(
                (
                    index
                    for index, project in enumerate(projects)
                    if project["id"] == entry["project_id"]
                ),
                None,
            )
            if project_index is None:
                st.warning("The previous project is unavailable; select an active project.")
                project_index = 0
            with st.form("edit_daily_timesheet_form"):
                edit_project_name = st.selectbox(
                    "Project",
                    project_names,
                    index=project_index,
                    key="edit_daily_project",
                )
                edit_project = projects[project_names.index(edit_project_name)]
                edit_task = st.text_input("Task", value=entry["task"])
                edit_hours = st.number_input(
                    "Hours",
                    min_value=0.01,
                    max_value=MAX_DAILY_HOURS,
                    value=float(entry["worked_hours"]),
                    step=0.25,
                )
                edit_billable = st.checkbox(
                    "Billable",
                    value=entry["is_billable"],
                    key="edit_daily_billable",
                )
                edit_comments = st.text_area(
                    "Comments",
                    value=entry.get("comments") or "",
                )
                update_entry = st.form_submit_button("Update entry")
            if update_entry:
                if len(edit_task.strip()) < 2:
                    st.error("Task must contain at least 2 characters.")
                    return
                other_hours = hours_today - float(entry["worked_hours"])
                if other_hours + edit_hours > MAX_DAILY_HOURS:
                    st.error(
                        f"Total worked hours for the day cannot exceed {MAX_DAILY_HOURS}."
                    )
                    return
                result = api_call(
                    client,
                    "PUT",
                    f"timesheets/{selected_id}",
                    json={
                        "project_id": edit_project["id"],
                        "work_date": selected_date.isoformat(),
                        "swon_won_number": edit_project["swon_won_number"],
                        "is_billable": edit_billable,
                        "task": edit_task.strip(),
                        "worked_hours": edit_hours,
                        "comments": edit_comments,
                    },
                )
                if result:
                    st.session_state.timesheet_notice = "Timesheet entry updated."
                    st.rerun()
            if entry["status"] == "DRAFT" and st.button(
                "Delete draft",
                key=f"delete-draft-{selected_id}",
            ):
                result = api_call(client, "DELETE", f"timesheets/{selected_id}")
                if result:
                    st.session_state.timesheet_notice = result["message"]
                    st.rerun()


def _render_week_submission(client: ApiClient, selected_date: date) -> None:
    week_start = monday_of(selected_date)
    weekly = api_call(
        client,
        "GET",
        "timesheets/weekly",
        params={"week_start": week_start.isoformat()},
    )
    if weekly is None:
        return

    entries = weekly["entries"]
    eligible_count = sum(
        entry["status"] in {"DRAFT", "REJECTED"} for entry in entries
    )
    st.caption(
        f"Week {weekly['week_start']} to {weekly['week_end']} · "
        f"{weekly['total_hours']:g} total hours · "
        f"{eligible_count} draft/rejected entries ready to submit"
    )
    issue = week_submission_issue(entries)
    if issue:
        st.warning(issue)
    if st.button(
        "Submit this week's timesheet",
        type="primary",
        disabled=issue is not None,
    ):
        result = api_call(
            client,
            "POST",
            "timesheets/submit-week",
            json={"week_start": week_start.isoformat()},
        )
        if result:
            st.session_state.timesheet_notice = result["message"]
            st.rerun()


def render_employee_dashboard(client: ApiClient, user: dict[str, Any]) -> None:
    st.header("My Timesheet")
    today = date.today()
    st.session_state.setdefault("calendar_month", today.replace(day=1))
    st.session_state.setdefault("selected_work_date", today)
    if notice := st.session_state.pop("timesheet_notice", None):
        st.success(notice)

    month = st.session_state.calendar_month
    previous, month_label, following = st.columns([1, 4, 1])
    if previous.button("← Previous month"):
        st.session_state.calendar_month = _shift_month(month, -1)
        st.session_state.selected_work_date = st.session_state.calendar_month
        st.rerun()
    month_label.subheader(f"{calendar.month_name[month.month]} {month.year}")
    if following.button("Next month →"):
        st.session_state.calendar_month = _shift_month(month, 1)
        st.session_state.selected_work_date = st.session_state.calendar_month
        st.rerun()

    monthly = api_call(
        client,
        "GET",
        "timesheets/monthly",
        params={"year": month.year, "month": month.month},
    )
    projects = project_options(client)
    if monthly is None or projects is None:
        return
    if user["role"] == "PROJECT_MANAGER":
        projects = managed_projects(projects, user["id"])

    entries = monthly["entries"]
    st.metric("Hours this month", f"{monthly['total_hours']:g}")
    _render_calendar(month, entries)

    st.divider()
    selected_date = st.session_state.selected_work_date
    _render_day_entries(client, selected_date, entries, projects, user)
    st.divider()
    _render_week_submission(client, selected_date)


def render_employee_history(client: ApiClient, user: dict[str, Any]) -> None:
    st.header("Timesheet History")
    history = api_call(client, "GET", "timesheets/history")
    if history is None:
        return
    if not history:
        st.info("No submitted timesheets yet.")
        return
    st.dataframe(history, width="stretch", hide_index=True)
    selected_id = st.selectbox("Approval history for entry", [row["id"] for row in history])
    approvals = api_call(client, "GET", f"approvals/{selected_id}/history")
    if approvals is not None:
        st.subheader(f"Approval history · entry #{selected_id}")
        if approvals:
            st.dataframe(approvals, width="stretch", hide_index=True)
        else:
            st.info("No approval action has been recorded for this entry.")
