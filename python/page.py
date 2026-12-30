"""The bridge between the web page and the calculator. Text in, text out, both JSON."""

import json
import sqlite3
from dataclasses import asdict

from calculator import LABELS, LIMIT_SQL, Plan, calculate, explain
from sample_data import FIRST_MONDAY, SCHEMA, WEEKS, Week, fill


def start() -> str:
    return json.dumps({"weeks": [{"name": name, **asdict(week)} for name, week in WEEKS], "sql": LIMIT_SQL})


def run(request: str) -> str:
    """Fill an empty database with the week on the page, then calculate from its rows."""
    asked = json.loads(request)
    try:
        week = Week(**asked["week"])
        plan = Plan(**asked["plan"])
    except ValueError as error:
        return json.dumps({"error": str(error)})

    db = sqlite3.connect(":memory:")
    db.executescript(SCHEMA)
    fill(db, FIRST_MONDAY, week)
    result = calculate(db, FIRST_MONDAY, plan)
    db.close()

    headline, reasons = explain(result)
    return json.dumps(
        {
            **asdict(result),
            "headline": headline,
            "label": LABELS[result.status],
            "reasons": reasons,
            "wrong_per_person": result.wrong_per_person,
            "capacity": plan.capacity,
            "planned": plan.planned,
        }
    )
