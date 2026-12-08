import sqlite3
import unittest
from datetime import date, datetime
from unittest.mock import patch

from backend.app import database
from backend.app.planner import study_planning as planning, study_sessions


class StudyPlanningTests(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.addCleanup(self.connection.close)
        database.create_tables(self.connection)
        study_sessions.migrate(self.connection)
        planning.migrate_goals(self.connection)
        for module in (planning, study_sessions):
            self.enterContext(patch.object(module, "local_now", return_value=datetime(2026, 12, 8, 8)))

    def activity(self, day, start="09:00", end="10:00", category="Study"):
        return self.connection.execute("""INSERT INTO activities
            (name, category, subject, activity_type, date, start_time, end_time)
            VALUES ('Session', ?, 'MATHS 102', 'one_time', ?, ?, ?)""",
            (category, day, start, end)).lastrowid

    def exam(self, name, day, start="10:00"):
        self.connection.execute("""INSERT INTO exams (name, category, subject, date, start_time, end_time)
            VALUES (?, 'University', ' maths 102 ', ?, ?, '12:00')""", (name, day, start))

    def test_only_formal_exam_without_future_study_is_flagged(self):
        self.exam("MATHS 102 Exam", "2026-12-11")
        self.exam("Quiz", "2026-12-10")
        self.exam("Later Exam", "2026-12-30")
        self.activity("2026-12-07")
        self.assertEqual([item["name"] for item in planning.exam_gaps(self.connection)], ["MATHS 102 Exam"])
        self.activity("2026-12-11", "9:00", "10:00")
        self.assertEqual(planning.exam_gaps(self.connection), [])

    def test_recovery_requires_confirmation_and_avoids_busy_time(self):
        missed = self.activity("2026-12-07")
        self.connection.commit()
        day = date(2026, 12, 7)
        with self.assertRaisesRegex(ValueError, "Record"):
            planning.recovery_slots(self.connection, missed, day)
        study_sessions.save_session(self.connection, missed, day, "missed", 0)
        self.activity("2026-12-08", "08:00", "10:00", "Class")
        self.exam("MATHS 102 Exam", "2026-12-08", "11:00")
        self.assertEqual(planning.recovery_slots(self.connection, missed, day), [
            {"date": "2026-12-08", "start": "10:00", "end": "11:00"},
        ])

    def test_goals_keep_actual_and_future_study_separate(self):
        past = self.activity("2026-12-07")
        self.activity("2026-12-09")
        self.activity("2026-12-14")
        self.connection.commit()
        study_sessions.save_session(self.connection, past, date(2026, 12, 7), "partly_done", 20)
        planning.save_goal(self.connection, " Maths   102 ", 120)
        [goal] = planning.weekly_goals(self.connection)["goals"]
        self.assertEqual((goal["logged_minutes"], goal["planned_minutes"], goal["unplanned_minutes"]), (20, 60, 40))
        planning.remove_goal(self.connection, "MATHS 102")
        self.assertEqual(planning.weekly_goals(self.connection)["goals"], [])
