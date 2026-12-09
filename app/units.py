"""Project time-unit, working-day and target-duration helpers.

Convention used by the application
---------------------------------
* The project start date is the start of time 0.
* For ``hari_kerja`` projects, the first working day is the first Monday-Friday
  on or after the start date.  Day offset 0 means the start of that first
  working day.
* An activity with ``ES = 0`` and ``duration = 3`` occupies the first three
  working days and finishes at the end of the third working day (``EF = 3``).
* The target duration is inclusive: the target date itself is a working day in
  the window.  For project #5, 2026-12-02 through 2027-01-26 contains 40
  Monday-Friday working days.
"""

from datetime import date, timedelta
import math


DURATION_BASES = ("hari_kerja", "hari_kalender")
DURATION_BASIS_LABELS = {
    "hari_kerja": "hari kerja (Senin-Jumat)",
    "hari_kalender": "hari kalender",
}


def duration_basis_of(project):
    """Return the project's duration basis, defaulting to working days."""
    raw = ""
    if project is not None:
        try:
            raw = str(project["duration_basis"] or "").strip().lower()
        except (KeyError, IndexError, TypeError):
            raw = ""
    return "hari_kalender" if "kalender" in raw else "hari_kerja"


def duration_basis_label(project):
    return DURATION_BASIS_LABELS[duration_basis_of(project)]


def unit_of(project):
    """Return the display unit while keeping legacy rows readable."""
    value = str(project["time_unit"] if project is not None else "hari").strip().lower()
    if value.startswith("minggu"):
        return "minggu"
    return "hari kerja" if duration_basis_of(project) == "hari_kerja" else "hari"


def parse_iso_date(value):
    try:
        return date.fromisoformat(str(value).strip())
    except (TypeError, ValueError):
        return None


def is_working_day(value):
    return value.weekday() < 5


def first_working_day(start):
    """Return the first Monday-Friday on or after ``start``."""
    current = start
    while not is_working_day(current):
        current += timedelta(days=1)
    return current


def working_days_inclusive(start, target):
    """Count Monday-Friday dates in the inclusive window ``start..target``."""
    if not start or not target or target < start:
        return 0
    current = start
    count = 0
    while current <= target:
        if is_working_day(current):
            count += 1
        current += timedelta(days=1)
    return count


def working_day_date(start, index):
    """Return the date of the zero-based working-day index on/after start."""
    if start is None or index < 0:
        return None
    current = first_working_day(start)
    seen = 0
    while True:
        if is_working_day(current):
            if seen == index:
                return current
            seen += 1
        current += timedelta(days=1)


def _calendar_offset_date(start, offset):
    if start is None or offset < 0:
        return None
    return start + timedelta(days=int(math.floor(offset)))


def _to_day_offset(project, value):
    """Convert a duration/offset in the display unit to a day count."""
    number = float(value)
    if unit_of(project) == "minggu":
        return number * (5.0 if duration_basis_of(project) == "hari_kerja" else 7.0)
    return number


def _duration_days(project, duration):
    return _to_day_offset(project, duration)


def project_target_duration(project):
    """Derive the inclusive target duration in the project's display unit."""
    if project is None:
        return None
    start = parse_iso_date(project["start_date"]) if "start_date" in project.keys() else None
    target = parse_iso_date(project["target_date"]) if "target_date" in project.keys() else None
    if not start or not target or target < start:
        return None

    if duration_basis_of(project) == "hari_kerja":
        days = working_days_inclusive(start, target)
        divisor = 5.0
    else:
        days = (target - start).days + 1
        divisor = 7.0

    if days <= 0:
        return None
    if unit_of(project) == "minggu":
        return days / divisor
    return float(days)


def default_target_duration(project):
    """Deprecated alias: return the project window, never an invented target."""
    return project_target_duration(project)


def project_finish_date(project, duration):
    """Map a project duration to the inclusive finish date.

    ``duration`` is expressed in the project's display unit.  For a 37-working-
    day project starting 2026-12-02, this returns 2027-01-21.
    """
    if project is None or duration is None:
        return None
    start = parse_iso_date(project["start_date"]) if "start_date" in project.keys() else None
    if not start:
        return None
    days = _duration_days(project, duration)
    if days <= 0:
        return first_working_day(start) if duration_basis_of(project) == "hari_kerja" else start
    if duration_basis_of(project) == "hari_kerja":
        return working_day_date(start, max(0, math.ceil(days) - 1))
    return start + timedelta(days=max(0, math.ceil(days) - 1))


def activity_start_date(project, offset):
    """Map an early-start offset to the calendar date on which work starts."""
    if project is None or offset is None:
        return None
    start = parse_iso_date(project["start_date"]) if "start_date" in project.keys() else None
    if not start:
        return None
    days = _to_day_offset(project, offset)
    if duration_basis_of(project) == "hari_kerja":
        return working_day_date(start, max(0, int(math.floor(days))))
    return _calendar_offset_date(start, days)


def activity_finish_date(project, offset):
    """Map an early-finish offset to the calendar date on which work ends."""
    if project is None or offset is None:
        return None
    start = parse_iso_date(project["start_date"]) if "start_date" in project.keys() else None
    if not start:
        return None
    days = _to_day_offset(project, offset)
    if days <= 0:
        return first_working_day(start) if duration_basis_of(project) == "hari_kerja" else start
    if duration_basis_of(project) == "hari_kerja":
        return working_day_date(start, max(0, math.ceil(days) - 1))
    return start + timedelta(days=max(0, math.ceil(days) - 1))
