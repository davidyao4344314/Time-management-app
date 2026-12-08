"""Read calendar occurrences for study planning suggestions."""

from datetime import date, datetime, timedelta

from backend.app.infrastructure.clock import local_now
from backend.app.planner.assessment_types import classify_assessment_name
from backend.app.planner.calendar import get_calendar_week, is_valid_activity_time
from backend.app.planner.exams import get_all_exams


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
    study = list(item for item in calendar_window(connection, today, last)
                 if item["event_type"] == "activity" and is_study(item))
    gaps = []
    for exam, day in upcoming_exams(connection, today, last):
        limit = exam.start_time if is_valid_activity_time(exam.start_time, exam.end_time) else "00:00"
        if day == today and limit <= now.strftime("%H:%M") and limit != "00:00":
            continue
        if any(subject_key(item["subject"]) == subject_key(exam.subject)
               and is_valid_activity_time(item["start_time"], item["end_time"])
               and (item["calendar_date"], item["start_time"]) >= (today.isoformat(), now.strftime("%H:%M"))
               and (item["calendar_date"], item["end_time"]) <= (day.isoformat(), limit)
               for item in study):
            continue
        gaps.append({"id": exam.id, "name": exam.name, "subject": exam.subject,
                     "date": day.isoformat(), "days_until": (day - today).days})
    return sorted(gaps, key=lambda item: (item["date"], item["id"]))
