// Runs the page's Python and SQL in the same runtime the browser uses.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { before, test } from "node:test";
import { loadPyodide } from "pyodide";
import { startCalculator } from "../web/python.js";

const plan = { minutes_per_week: 600, minutes_per_report: 20, margin_percent: 70 };
let calculator;

before(async () => {
  const read = (name) => readFile(new URL(`../python/${name}`, import.meta.url), "utf8");
  calculator = await startCalculator(loadPyodide, {}, read);
});

test("the ready-made weeks give the numbers the README shows", () => {
  const seen = calculator.weeks.map(({ name, ...week }) => {
    const { status, limit, limit_from_reports } = calculator.run(week, plan);
    return [name, status, limit, limit_from_reports];
  });
  assert.deepEqual(seen, [
    ["The article's week", "unchecked", 70, 70],
    ["The same week, with a sample read", "room", 70, 70],
    ["People stop reporting", "room", 52, 280],
    ["No reports and no sample", "unknown", null, null],
  ]);
});

test("a silent week has no rate instead of a rate of zero", () => {
  const { name, ...week } = calculator.weeks[3];
  assert.equal(calculator.run(week, plan).wrong_per_person, null);
});

test("impossible numbers come back as a sentence, not a crash", () => {
  const { name, ...week } = calculator.weeks[0];
  assert.match(calculator.run({ ...week, answers_read: 500 }, plan).error, /sample cannot be larger/);
});
