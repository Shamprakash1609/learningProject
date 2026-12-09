from datetime import date

from screens.common import hours_on_date, managed_projects, week_submission_issue


def test_daily_hours_include_every_existing_status():
    entries = [
        {"work_date": "2026-12-09", "worked_hours": 7.5, "status": "APPROVED"},
        {"work_date": "2026-12-09", "worked_hours": 4.0, "status": "DRAFT"},
        {"work_date": "2026-12-10", "worked_hours": 3.0, "status": "REJECTED"},
    ]

    assert hours_on_date(entries, date(2026, 12, 9)) == 11.5


def test_project_manager_projects_are_scoped_to_the_assigned_manager():
    projects = [
        {"id": 1, "project_manager_id": 7},
        {"id": 2, "project_manager_id": 8},
        {"id": 3, "project_manager_id": 7},
    ]

    assert [project["id"] for project in managed_projects(projects, 7)] == [1, 3]


def test_week_submission_checks_eligibility_and_daily_weekly_limits():
    no_eligible_entries = [
        {"work_date": "2026-12-07", "worked_hours": 8, "status": "SUBMITTED"}
    ]
    assert "no draft or rejected" in week_submission_issue(no_eligible_entries)

    valid_week = [
        {"work_date": "2026-12-07", "worked_hours": 24, "status": "DRAFT"},
        {"work_date": "2026-12-08", "worked_hours": 24, "status": "APPROVED"},
        {"work_date": "2026-12-09", "worked_hours": 24, "status": "SUBMITTED"},
        {"work_date": "2026-12-10", "worked_hours": 12, "status": "REJECTED"},
    ]
    assert week_submission_issue(valid_week) is None

    over_daily_limit = valid_week + [
        {"work_date": "2026-12-07", "worked_hours": 1, "status": "SUBMITTED"}
    ]
    assert "2026-12-07" in week_submission_issue(over_daily_limit)

    over_weekly_limit = valid_week + [
        {"work_date": "2026-12-11", "worked_hours": 1, "status": "APPROVED"}
    ]
    assert "no more than 84.0 hours" in week_submission_issue(over_weekly_limit)
