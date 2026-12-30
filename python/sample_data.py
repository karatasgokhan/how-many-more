"""Fictional weeks for trying the calculator. No row here comes from a real company."""

import sqlite3
import sys
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path

SCHEMA = """
CREATE TABLE answers (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE reports (id INTEGER PRIMARY KEY, answer_id INTEGER NOT NULL REFERENCES answers, created_at TEXT NOT NULL);
CREATE TABLE reviews (answer_id INTEGER PRIMARY KEY REFERENCES answers, is_wrong INTEGER NOT NULL CHECK (is_wrong IN (0, 1)));
"""

MAX_ROWS = 20_000


@dataclass(frozen=True)
class Week:
    active_users: int
    answers: int
    reports: int
    answers_read: int = 0
    found_wrong: int = 0

    def __post_init__(self):
        if min(self.active_users, self.answers, self.reports, self.answers_read, self.found_wrong) < 0:
            raise ValueError("Counts cannot be negative.")
        if max(self.answers, self.reports) > MAX_ROWS:
            raise ValueError(f"This demo stops at {MAX_ROWS:,} answers or reports.")
        if self.active_users > self.answers:
            raise ValueError("An active user has at least one answer, so answers cannot be fewer than active users.")
        if self.answers and not self.active_users:
            raise ValueError("Answers need at least one active user.")
        if self.reports and not self.answers:
            raise ValueError("Reports need at least one answer.")
        if self.answers_read > self.answers:
            raise ValueError("The sample cannot be larger than the number of answers.")
        if self.found_wrong > self.answers_read:
            raise ValueError("Wrong answers in the sample cannot outnumber the sample.")


FIRST_MONDAY = date(2027, 1, 4)

WEEKS = [
    ("The article's week", Week(40, 200, 12)),
    ("The same week, with a sample read", Week(40, 200, 12, answers_read=50, found_wrong=3)),
    ("People stop reporting", Week(40, 200, 3, answers_read=50, found_wrong=4)),
    ("No reports and no sample", Week(40, 200, 0)),
]


def fill(db: sqlite3.Connection, start: date, week: Week) -> None:
    """Write as many rows as the week describes, spread over its seven days."""
    first = db.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM answers").fetchone()[0]

    def moment(i: int, count: int) -> str:
        return (datetime.combine(start, time()) + timedelta(days=7) * i / count).isoformat(sep=" ", timespec="seconds")

    db.executemany(
        "INSERT INTO answers VALUES (?, ?, ?)",
        ((first + i, i % week.active_users + 1, moment(i, week.answers)) for i in range(week.answers)),
    )
    db.executemany(
        "INSERT INTO reports (answer_id, created_at) VALUES (?, ?)",
        ((first + i % week.answers, moment(i, week.reports)) for i in range(week.reports)),
    )
    db.executemany(
        "INSERT INTO reviews VALUES (?, ?)",
        ((first + i, int(i < week.found_wrong)) for i in range(week.answers_read)),
    )


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("Usage: python3 python/sample_data.py sample.db")
    path = Path(sys.argv[1])
    if path.exists():
        sys.exit(f"{path} already exists. Choose another name.")
    db = sqlite3.connect(path)
    with db:
        db.executescript(SCHEMA)
        for number, (name, week) in enumerate(WEEKS):
            start = FIRST_MONDAY + timedelta(weeks=number)
            fill(db, start, week)
            print(f"{start}  {name}")
    db.close()


if __name__ == "__main__":
    main()
