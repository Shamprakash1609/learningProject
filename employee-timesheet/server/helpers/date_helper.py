import calendar
from datetime import date, timedelta


def get_week_bounds(target_date: date | None = None) -> tuple[date, date]:
    """Return (monday, sunday) for the week containing target_date (defaults to today)."""
    ref = target_date or date.today()
    monday = ref - timedelta(days=ref.weekday())
    sunday = monday + timedelta(days=6)
    return monday, sunday


def get_month_bounds(year: int | None = None, month: int | None = None) -> tuple[date, date]:
    """Return (first_day, last_day) for the given year and month."""
    today = date.today()
    target_year = year or today.year
    target_month = month or today.month
    _, last_day = calendar.monthrange(target_year, target_month)
    return date(target_year, target_month, 1), date(target_year, target_month, last_day)
