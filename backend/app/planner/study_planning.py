"""Read calendar occurrences for study planning suggestions."""

from datetime import date, datetime, timedelta

from backend.app.infrastructure.clock import local_now
from backend.app.planner.assessment_types import classify_assessment_name
from backend.app.planner.calendar import get_calendar_week
from backend.app.planner.exams import get_all_exams
from backend.app.planner.study_sessions import list_sessions, SessionNotFoundError


def subject_key(subject):
    return " ".join((subject or "").casefold().split())


def is_study(item):
    return item["category"].strip().casefold() == "study"


def calendar_window(connection, first, last):
    for offset in range(0, (last - first).days + 1, 7):
        for item in get_calendar_week(connection, first + timedelta(days=offset), include_exams=True):
            if item["calendar_date"] <= last.isoformat():
                yield item


def upcoming_exams(connection, first, last=None):
    for exam in get_all_exams(connection):
        if classify_assessment_name(exam.name) != "exam" or not subject_key(exam.subject):
            continue
        try:
            day = date.fromisoformat(exam.date)
        except (TypeError, ValueError):
            continue
        if day >= first and (last is None or day <= last):
            yield exam, day


def exam_gaps(connection):
    now = local_now()
    today = now.date()
    last = today + timedelta(days=14)
    study = [(item, timed_interval(item)) for item in calendar_window(connection, today, last)
             if item["event_type"] == "activity" and is_study(item)]
    current_minute = now.hour * 60 + now.minute
    gaps = []
    for exam, day in upcoming_exams(connection, today, last):
        limit = minute_of_day(exam.start_time)
        if day == today and limit is not None and limit <= current_minute:
            continue
        if any(subject_key(item["subject"]) == subject_key(exam.subject)
               and interval is not None
               and (item["calendar_date"], interval[0]) >= (today.isoformat(), current_minute)
               and (item["calendar_date"], interval[1]) <= (day.isoformat(), limit or 0)
               for item, interval in study):
            continue
        gaps.append({"id": exam.id, "name": exam.name, "subject": exam.subject,
                     "date": day.isoformat(), "days_until": (day - today).days})
    return sorted(gaps, key=lambda item: (item["date"], item["id"]))


def minute_of_day(value):
    try:
        parsed = datetime.strptime(value, "%H:%M")
    except (TypeError, ValueError):
        return None
    return parsed.hour * 60 + parsed.minute


def timed_interval(item):
    start, end = (minute_of_day(item[field]) for field in ("start_time", "end_time"))
    return (start, end) if start is not None and end is not None and start < end else None


def recovery_slots(connection, activity_id, session_date):
    session = next((item for item in list_sessions(connection, session_date)["sessions"]
                    if item["activity_id"] == activity_id), None)
    if session is None:
        raise SessionNotFoundError("Session not found.")
    completion = session["completion"] or {}
    if completion.get("status") != "missed" or completion.get("automatic") or not is_study(session):
        raise ValueError("Record a study session as Missed before looking for another time.")
    interval = timed_interval(session)
    if interval is None:
        raise ValueError("Set a start and end time on the study session to look for a replacement.")
    duration = interval[1] - interval[0]
    now = local_now()
    today = now.date()
    limit = today + timedelta(days=6)
    exam_times = ((day, minute_of_day(record.start_time)) for record, day in upcoming_exams(connection, today)
                  if subject_key(record.subject) == subject_key(session["subject"]))
    exam = min(((day, start or 0) for day, start in exam_times
                if day > today or start is None or start > now.hour * 60 + now.minute), default=None)
    if exam:
        limit = min(limit, exam[0])
    events = list(calendar_window(connection, today, limit))
    slots = []
    for offset in range((limit - today).days + 1):
        day = today + timedelta(days=offset)
        day_text = day.isoformat()
        items = [event for event in events if event["calendar_date"] == day_text]
        # Untimed commitments make that day uncertain.
        busy = [timed_interval(item) for item in items]
        if None in busy:
            continue
        earliest = max(8 * 60, (now.hour * 60 + now.minute) + 1) if day == today else 8 * 60
        end_limit = min(21 * 60, exam[1]) if exam and day == exam[0] else 21 * 60
        for start in range(((earliest + 14) // 15) * 15, end_limit - duration + 1, 15):
            end = start + duration
            if any(start < busy_end and busy_start < end for busy_start, busy_end in busy):
                continue
            if slots and slots[-1]["date"] == day_text and start < minute_of_day(slots[-1]["end"]):
                continue
            slots.append({"date": day_text, "start": f"{start // 60:02}:{start % 60:02}",
                          "end": f"{end // 60:02}:{end % 60:02}"})
            if len(slots) == 2:
                return slots
    return slots


def migrate_goals(connection, *, commit=True):
    connection.execute("""CREATE TABLE IF NOT EXISTS weekly_study_goals (
        subject_key TEXT PRIMARY KEY,
        subject TEXT NOT NULL,
        target_minutes INTEGER NOT NULL CHECK (target_minutes BETWEEN 1 AND 10080)
    )""")
    if commit:
        connection.commit()


def save_goal(connection, subject, target_minutes):
    subject = " ".join(subject.split())
    if not subject:
        raise ValueError("Enter a subject.")
    connection.execute("""INSERT INTO weekly_study_goals VALUES (?, ?, ?)
        ON CONFLICT(subject_key) DO UPDATE SET
            subject = excluded.subject, target_minutes = excluded.target_minutes""",
        (subject_key(subject), subject, target_minutes))


def remove_goal(connection, subject):
    connection.execute("DELETE FROM weekly_study_goals WHERE subject_key = ?", (subject_key(subject),))


def weekly_goals(connection):
    now = local_now()
    today = now.date()
    monday = today - timedelta(days=today.weekday())
    sunday = monday + timedelta(days=6)
    goals = {key: {"subject": subject, "target_minutes": target, "logged_minutes": 0, "planned_minutes": 0}
             for key, subject, target in connection.execute(
                 "SELECT subject_key, subject, target_minutes FROM weekly_study_goals ORDER BY subject_key")}
    recorded = set()
    for activity_id, day, subject, category, minutes in connection.execute(
            """SELECT activity_id, session_date, subject, category, actual_minutes
               FROM study_sessions WHERE session_date BETWEEN ? AND ?""", (monday.isoformat(), today.isoformat())):
        recorded.add((activity_id, day))
        goal = goals.get(subject_key(subject))
        if goal is not None and is_study({"category": category}):
            goal["logged_minutes"] += minutes

    current = (today.isoformat(), now.hour * 60 + now.minute)
    if goals:
        for item in calendar_window(connection, today, sunday):
            goal = goals.get(subject_key(item["subject"]))
            if goal is None or item["event_type"] != "activity" or not is_study(item):
                continue
            day = item["calendar_date"]
            interval = timed_interval(item)
            if interval and (day, interval[0]) > current and (item["id"], day) not in recorded:
                goal["planned_minutes"] += interval[1] - interval[0]
    for goal in goals.values():
        goal["unplanned_minutes"] = max(0, goal["target_minutes"] - goal["logged_minutes"] - goal["planned_minutes"])
    return {"start": monday.isoformat(), "end": sunday.isoformat(), "goals": list(goals.values())}
