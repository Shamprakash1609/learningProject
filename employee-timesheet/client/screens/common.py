from datetime import date, timedelta
from typing import Any

import streamlit as st

from api_client import ApiClient, ApiError

MAX_DAILY_HOURS = 24.0
MAX_WEEKLY_HOURS = 84.0


def monday_of(value: date) -> date:
    return value - timedelta(days=value.weekday())


def managed_projects(
    projects: list[dict[str, Any]],
    manager_id: int,
) -> list[dict[str, Any]]:
    return [
        project
        for project in projects
        if project["project_manager_id"] == manager_id
    ]


def hours_on_date(entries: list[dict[str, Any]], work_date: date) -> float:
    target_date = work_date.isoformat()
    return sum(
        float(entry["worked_hours"])
        for entry in entries
        if entry["work_date"] == target_date
    )


def week_submission_issue(entries: list[dict[str, Any]]) -> str | None:
    eligible = [
        entry
        for entry in entries
        if entry["status"] in {"DRAFT", "REJECTED"}
    ]
    if not eligible:
        return "There are no draft or rejected entries to submit for this week."

    daily_totals: dict[str, float] = {}
    for entry in entries:
        work_date = entry["work_date"]
        daily_totals[work_date] = daily_totals.get(work_date, 0.0) + float(
            entry["worked_hours"]
        )
    over_limit_date = next(
        (work_date for work_date, hours in daily_totals.items() if hours > MAX_DAILY_HOURS),
        None,
    )
    if over_limit_date is not None:
        return f"Total hours on {over_limit_date} exceed {MAX_DAILY_HOURS}."

    weekly_total = sum(float(entry["worked_hours"]) for entry in entries)
    if weekly_total <= 0 or weekly_total > MAX_WEEKLY_HOURS:
        return f"Weekly total must be greater than 0 and no more than {MAX_WEEKLY_HOURS} hours."
    return None


def api_call(
    client: ApiClient,
    method: str,
    path: str,
    *,
    params: dict[str, Any] | None = None,
    json: dict[str, Any] | None = None,
) -> Any:
    try:
        return client.request(method, path, params=params, json=json)
    except ApiError as exc:
        st.error(f"API error{f' ({exc.status_code})' if exc.status_code else ''}: {exc}")
        return None


def show_table(records: Any, *, empty_message: str = "No records found.") -> None:
    if records is None:
        return
    if not records:
        st.info(empty_message)
    elif isinstance(records, list):
        st.dataframe(records, width="stretch", hide_index=True)
    elif isinstance(records, dict):
        st.json(records)


def project_options(client: ApiClient) -> list[dict[str, Any]] | None:
    result = api_call(
        client,
        "GET",
        "projects/",
        params={"limit": 500, "is_active": True},
    )
    if result is None:
        return None
    if not isinstance(result, list):
        st.error("Unexpected response from the projects endpoint.")
        return None
    return result


def project_label(project: dict[str, Any]) -> str:
    return f"{project['project_name']} (#{project['id']})"


def metric_row(values: list[tuple[str, Any]]) -> None:
    columns = st.columns(len(values))
    for column, (label, value) in zip(columns, values):
        column.metric(label, value)
