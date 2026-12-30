"""How many people can an internal AI assistant open to next?

limit.sql counts one week and does the division. This file decides whether the
number may be used, because a week without reports is not the same as a week
without mistakes.
"""

from __future__ import annotations

import argparse
import sqlite3
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

LIMIT_SQL = (Path(__file__).parent / "limit.sql").read_text(encoding="utf-8")

ROOM = "room"  # the group can grow up to the limit
FULL = "full"  # the current group already fills the planned time
UNCHECKED = "unchecked"  # there is a number, but it rests on reports alone
UNKNOWN = "unknown"  # nothing to calculate from

LABELS = {
    ROOM: "Room to grow",
    FULL: "No room to grow",
    UNCHECKED: "Not checked yet",
    UNKNOWN: "Keep the group as it is",
}


@dataclass(frozen=True)
class Plan:
    """The time the team sets aside for wrong answers."""

    minutes_per_week: int
    minutes_per_report: int
    margin_percent: int = 70  # a starting point, not a measured value

    def __post_init__(self):
        if self.minutes_per_week < 1 or self.minutes_per_report < 1:
            raise ValueError("Time per week and time per report must be at least one minute.")
        if not 1 <= self.margin_percent <= 100:
            raise ValueError("The share of capacity to plan with must be between 1 and 100.")

    @property
    def capacity(self) -> float:
        """Reports the team can handle in a week if nothing else comes up."""
        return self.minutes_per_week / self.minutes_per_report

    @property
    def planned(self) -> float:
        """The part of that capacity the calculation is allowed to use."""
        return self.capacity * self.margin_percent / 100


@dataclass(frozen=True)
class Result:
    status: str
    limit: int | None  # active users, or None when there is no number to give
    limit_from_reports: int | None  # what reports alone would allow
    active_users: int
    answers: int
    reports: int
    answers_read: int
    found_wrong: int
    expected_wrong: float  # per week, from the current group
    hidden_rate: float | None  # wrong rate a clean sample cannot rule out

    @property
    def wrong_per_person(self) -> float | None:
        """None when nothing was found, because that is not the same as a rate of zero."""
        return self.expected_wrong / self.active_users if self.expected_wrong else None


def hidden_rate(answers_read: int) -> float:
    """Highest wrong rate that would still give a clean sample 5 times in 100."""
    return 1 - 0.05 ** (1 / answers_read)


def calculate(db: sqlite3.Connection, week_start: date, plan: Plan) -> Result:
    row = db.execute(
        LIMIT_SQL,
        {
            "week_start": week_start.isoformat(),
            "week_end": (week_start + timedelta(days=7)).isoformat(),
            "minutes_per_week": plan.minutes_per_week,
            "minutes_per_report": plan.minutes_per_report,
            "margin_percent": plan.margin_percent,
        },
    ).fetchone()
    active, answers, reports, read, wrong, expected, from_reports, limit = row

    clean_sample = read > 0 and wrong == 0
    hidden = hidden_rate(read) if clean_sample else None

    # A clean sample counts as a check only if it is large enough to notice a
    # wrong rate that would already fill the planned time with today's group.
    checked = read > 0 and (hidden is None or hidden * answers <= plan.planned)

    if limit is None:
        status = UNKNOWN
    elif limit <= active:
        status = FULL
    elif not checked:
        status = UNCHECKED
    else:
        status = ROOM

    return Result(
        status=status,
        limit=limit,
        limit_from_reports=from_reports,
        active_users=active,
        answers=answers,
        reports=reports,
        answers_read=read,
        found_wrong=wrong,
        expected_wrong=expected,
        hidden_rate=hidden,
    )


def explain(result: Result) -> tuple[str, list[str]]:
    """A headline and the reasons behind it, shared by the page and the command line."""
    r = result
    reasons = []
    people = "1 person" if r.limit == 1 else f"{r.limit} people"

    if r.active_users == 0:
        return "No number", ["Nobody used the assistant that week."]

    if r.status == UNKNOWN:
        headline = "No number"
        reasons.append("Nobody reported a wrong answer. That can also mean people stopped reporting.")
    elif r.status == FULL:
        headline = people
        if r.limit == r.active_users:
            reasons.append("That is the group you have now. Adding anyone needs fewer wrong answers or more time.")
        else:
            reasons.append(f"You already have {r.active_users}. Close the wrong answers or set aside more time before adding anyone.")
    elif r.status == UNCHECKED:
        headline = people
        reasons.append("This number trusts the reports, and people may have stopped reporting. Read a random sample of answers before you use it.")
    else:
        headline = people
        reasons.append(f"You have {r.active_users} now, so there is room for {r.limit - r.active_users} more.")

    if r.answers_read == 0:
        if r.status != UNCHECKED:
            reasons.append("Nobody has read a sample of that week's answers.")
    elif r.found_wrong == 0:
        reasons.append(
            f"The sample of {r.answers_read} was clean. "
            f"That still cannot rule out a wrong rate of up to {r.hidden_rate:.0%}"
            + (", so it is too small to count as a check." if r.status == UNCHECKED else ".")
        )
    else:
        in_all = r.found_wrong / r.answers_read * r.answers
        used = "The sample shows more, so the sample is used" if in_all > r.reports else "The reports show at least as many, so the reports are used"
        reasons.append(
            f"{r.found_wrong} wrong in a sample of {r.answers_read} means about {in_all:.0f} "
            f"in all {r.answers} answers, against {r.reports} reported. {used}."
        )

    if r.limit_from_reports is not None and r.limit != r.limit_from_reports:
        reasons.append(f"Reports alone would have allowed {r.limit_from_reports}.")

    return headline, reasons


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("database", type=Path, help="SQLite file with answers, reports and reviews")
    parser.add_argument("--week", type=date.fromisoformat, required=True, help="first day of the week, like 2027-01-04")
    parser.add_argument("--hours", type=float, required=True, help="hours the whole team sets aside in a week")
    parser.add_argument("--minutes", type=int, required=True, help="minutes one report takes, reply included")
    parser.add_argument("--margin", type=int, default=70, help="percent of capacity to plan with (default 70)")
    args = parser.parse_args()

    if not args.database.is_file():
        parser.error(f"there is no file at {args.database}")
    try:
        plan = Plan(round(args.hours * 60), args.minutes, args.margin)
    except ValueError as error:
        parser.error(str(error))

    # Read only: the calculator never changes the data it is pointed at.
    db = sqlite3.connect(f"{args.database.resolve().as_uri()}?mode=ro", uri=True)
    try:
        result = calculate(db, args.week, plan)
    except sqlite3.OperationalError as error:
        parser.error(f"could not read the tables: {error}")
    finally:
        db.close()

    headline, reasons = explain(result)
    print(f"Largest group: {headline} ({LABELS[result.status].lower()})")
    rate = result.wrong_per_person
    print(f"Wrong answers per person per week: {'unknown' if rate is None else f'{rate:.2f}'}")
    print(f"Planned capacity: {plan.planned:g} of {plan.capacity:g} reports a week")
    for reason in reasons:
        print(f"- {reason}")


if __name__ == "__main__":
    main()
