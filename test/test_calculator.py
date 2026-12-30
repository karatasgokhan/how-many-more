import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from datetime import date, timedelta
from fractions import Fraction
from pathlib import Path

PYTHON = Path(__file__).parent.parent / "python"
sys.path.insert(0, str(PYTHON))

import page
from calculator import FULL, ROOM, UNCHECKED, UNKNOWN, Plan, calculate, explain
from sample_data import FIRST_MONDAY, SCHEMA, WEEKS, Week, fill

# Two people, five hours each, twenty minutes a report.
PLAN = Plan(minutes_per_week=600, minutes_per_report=20)

# The query as printed in the article.
ARTICLE_SQL = """
WITH week AS (
  SELECT
    (SELECT COUNT(DISTINCT user_id) FROM answers
      WHERE created_at >= :week_start AND created_at < :week_end) AS active_users,
    (SELECT COUNT(*) FROM reports
      WHERE created_at >= :week_start AND created_at < :week_end) AS reports
)
SELECT
  active_users,
  reports,
  FLOOR(0.7 * :weekly_capacity * active_users / NULLIF(reports, 0)) AS max_active_users
FROM week;
"""


def database(*weeks):
    db = sqlite3.connect(":memory:")
    db.executescript(SCHEMA)
    for number, week in enumerate(weeks):
        fill(db, FIRST_MONDAY + timedelta(weeks=number), week)
    return db


def result_for(week, plan=PLAN):
    db = database(week)
    try:
        return calculate(db, FIRST_MONDAY, plan)
    finally:
        db.close()


class ArticleExample(unittest.TestCase):
    def test_capacity_is_30_and_21_of_it_is_planned(self):
        self.assertEqual((PLAN.capacity, PLAN.planned), (30, 21))

    def test_12_reports_from_40_people_allow_70(self):
        result = result_for(Week(40, 200, 12))
        self.assertEqual(result.limit, 70)
        self.assertAlmostEqual(result.wrong_per_person, 0.3)

    def test_the_query_in_the_article_gives_the_same_number(self):
        db = database(Week(40, 200, 12))
        row = db.execute(ARTICLE_SQL, {"week_start": "2027-01-04", "week_end": "2027-01-11", "weekly_capacity": 30}).fetchone()
        db.close()
        self.assertEqual(row, (40, 12, 70))

    def test_the_rate_needed_for_400_people(self):
        self.assertAlmostEqual(PLAN.planned / 400, 0.0525)


class Silence(unittest.TestCase):
    def test_no_reports_and_no_sample_gives_no_number(self):
        result = result_for(Week(40, 200, 0))
        self.assertEqual((result.status, result.limit), (UNKNOWN, None))
        self.assertIn("people stopped reporting", explain(result)[1][0])

    def test_no_reports_and_a_clean_sample_still_gives_no_number(self):
        result = result_for(Week(40, 200, 0, answers_read=50))
        self.assertEqual((result.status, result.limit), (UNKNOWN, None))

    def test_nothing_found_is_an_unknown_rate_and_not_zero(self):
        for week in [Week(40, 200, 0), Week(40, 200, 0, answers_read=50)]:
            self.assertIsNone(result_for(week).wrong_per_person)

    def test_no_reports_but_mistakes_in_the_sample_gives_the_sample_limit(self):
        # 4 of 50 read, 200 answers: about 16 wrong, 0.4 a person, 21 / 0.4 = 52.5.
        result = result_for(Week(40, 200, 0, answers_read=50, found_wrong=4))
        self.assertEqual((result.status, result.limit), (ROOM, 52))

    def test_fewer_reports_do_not_allow_a_larger_group_when_the_sample_finds_mistakes(self):
        result = result_for(Week(40, 200, 3, answers_read=50, found_wrong=4))
        self.assertEqual((result.limit_from_reports, result.limit), (280, 52))

    def test_reports_without_a_sample_are_marked_unchecked(self):
        self.assertEqual(result_for(Week(40, 200, 12)).status, UNCHECKED)


class Sample(unittest.TestCase):
    def test_reports_are_used_when_the_sample_finds_fewer_mistakes(self):
        result = result_for(Week(40, 200, 12, answers_read=50, found_wrong=1))
        self.assertEqual((result.status, result.limit), (ROOM, 70))

    def test_a_tiny_clean_sample_does_not_count_as_a_check(self):
        self.assertEqual(result_for(Week(40, 200, 12, answers_read=5)).status, UNCHECKED)
        self.assertEqual(result_for(Week(40, 200, 12, answers_read=50)).status, ROOM)

    def test_clean_sample_of_50_leaves_about_6_percent_open(self):
        self.assertAlmostEqual(result_for(Week(40, 200, 12, answers_read=50)).hidden_rate, 0.058, places=3)


class Limits(unittest.TestCase):
    def test_a_limit_below_the_current_group_means_nobody_is_added(self):
        result = result_for(Week(40, 200, 30))
        self.assertEqual((result.status, result.limit), (FULL, 28))

    def test_a_limit_equal_to_the_current_group_means_nobody_is_added(self):
        self.assertEqual(result_for(Week(40, 200, 21)).status, FULL)

    def test_one_person_is_not_called_people(self):
        result = result_for(Week(2, 200, 40))
        self.assertEqual((result.limit, explain(result)[0]), (1, "1 person"))

    def test_a_week_without_users(self):
        result = result_for(Week(0, 0, 0))
        self.assertEqual((result.status, result.wrong_per_person), (UNKNOWN, None))
        self.assertIn("Nobody used", explain(result)[1][0])

    def test_rounds_down_exactly(self):
        for hours in range(1, 21):
            for reports in range(1, 41):
                for wrong in (0, 1, 7):
                    week = Week(40, 210, reports, answers_read=30, found_wrong=wrong)
                    expected = max(Fraction(reports), Fraction(wrong * 210, 30))
                    limit = Fraction(70, 100) * Fraction(hours * 60, 20) * 40 / expected
                    self.assertEqual(result_for(week, Plan(hours * 60, 20)).limit, limit.__floor__())

    def test_impossible_input_is_refused(self):
        for counts in [(5, 3, 0), (0, 3, 0), (1, 5, 0, 6), (1, 5, 0, 2, 3), (1, 5, -1), (1, 30_000, 0), (0, 0, 2)]:
            with self.assertRaises(ValueError, msg=counts):
                Week(*counts)
        for plan in [(0, 20, 70), (600, 0, 70), (600, 20, 0), (600, 20, 101)]:
            with self.assertRaises(ValueError, msg=plan):
                Plan(*plan)


class Weeks(unittest.TestCase):
    def test_only_rows_of_the_asked_week_count(self):
        weeks = [week for _, week in WEEKS]
        db = database(*weeks)
        for number, week in enumerate(weeks):
            r = calculate(db, FIRST_MONDAY + timedelta(weeks=number), PLAN)
            self.assertEqual((r.active_users, r.answers, r.reports, r.answers_read, r.found_wrong),
                             (week.active_users, week.answers, week.reports, week.answers_read, week.found_wrong))
        db.close()


class Page(unittest.TestCase):
    def test_runs_a_week_and_reports_bad_input_as_text(self):
        plan = {"minutes_per_week": 600, "minutes_per_report": 20, "margin_percent": 70}
        week = {"active_users": 40, "answers": 200, "reports": 12, "answers_read": 0, "found_wrong": 0}
        good = json.loads(page.run(json.dumps({"week": week, "plan": plan})))
        self.assertEqual((good["limit"], good["headline"], good["label"]), (70, "70 people", "Not checked yet"))
        bad = json.loads(page.run(json.dumps({"week": {**week, "answers": 10}, "plan": plan})))
        self.assertIn("fewer than active users", bad["error"])


class CommandLine(unittest.TestCase):
    def run_file(self, *args):
        return subprocess.run([sys.executable, *map(str, args)], capture_output=True, text=True)

    def test_sample_file_from_start_to_finish(self):
        with tempfile.TemporaryDirectory() as folder:
            db = Path(folder) / "sample file.db"
            self.assertEqual(self.run_file(PYTHON / "sample_data.py", db).returncode, 0)
            third = FIRST_MONDAY + timedelta(weeks=2)
            done = self.run_file(PYTHON / "calculator.py", db, "--week", third, "--hours", 10, "--minutes", 20)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertIn("Largest group: 52 people (room to grow)", done.stdout)
            self.assertIn("Reports alone would have allowed 280.", done.stdout)

    def test_a_silent_week_does_not_print_a_rate_of_zero(self):
        with tempfile.TemporaryDirectory() as folder:
            db = Path(folder) / "sample.db"
            self.run_file(PYTHON / "sample_data.py", db)
            fourth = FIRST_MONDAY + timedelta(weeks=3)
            done = self.run_file(PYTHON / "calculator.py", db, "--week", fourth, "--hours", 10, "--minutes", 20)
            self.assertIn("Largest group: No number (keep the group as it is)", done.stdout)
            self.assertIn("Wrong answers per person per week: unknown", done.stdout)
            self.assertNotIn("0.00", done.stdout)

    def test_a_missing_file_is_not_created(self):
        with tempfile.TemporaryDirectory() as folder:
            db = Path(folder) / "typo.db"
            done = self.run_file(PYTHON / "calculator.py", db, "--week", date(2027, 1, 4), "--hours", 10, "--minutes", 20)
            self.assertNotEqual(done.returncode, 0)
            self.assertFalse(db.exists())


if __name__ == "__main__":
    unittest.main()
