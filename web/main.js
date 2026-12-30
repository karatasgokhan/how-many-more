import { startCalculator } from "./python.js";

const $ = (id) => document.getElementById(id);
const form = $("form");
const number = new Intl.NumberFormat("en", { maximumFractionDigits: 1 });
const rate = new Intl.NumberFormat("en", { maximumFractionDigits: 2 });

let calculator;

async function readFile(name) {
  const response = await fetch(`python/${name}`);
  if (!response.ok) throw new Error(`${name}: ${response.status}`);
  return response.text();
}

function count(name) {
  const field = form.elements[name];
  return field.value.trim() === "" ? NaN : Number(field.value);
}

function showWeek(week) {
  for (const name of ["active_users", "answers", "reports", "answers_read", "found_wrong"]) {
    form.elements[name].value = week[name];
  }
}

function markPreset() {
  const current = calculator.weeks.findIndex((week) =>
    Object.entries(week).every(([name, value]) => name === "name" || count(name) === value),
  );
  [...$("presets").children].forEach((button, i) => button.setAttribute("aria-pressed", String(i === current)));
}

function row(label, people, wrong, result, scale) {
  const line = document.createElement("div");
  line.className = "bar-row";
  const name = document.createElement("dt");
  name.textContent = `${label}: ${number.format(people)} ${people === 1 ? "person" : "people"}`;
  const value = document.createElement("dd");
  const text = document.createElement("span");
  text.textContent = `${number.format(wrong)} a week`;
  const track = document.createElement("span");
  track.className = "track";
  const bar = document.createElement("i");
  bar.className = wrong > result.planned + 1e-9 ? "over" : "within";
  bar.style.width = `${(100 * wrong) / scale}%`;
  const mark = document.createElement("b");
  mark.style.left = `${(100 * result.planned) / scale}%`;
  track.append(bar, mark);
  value.append(text, track);
  line.append(name, value);
  return line;
}

function showBars(result, wanted) {
  const bars = $("bars");
  bars.replaceChildren();
  const known = result.expected_wrong > 0;
  $("bars-empty").hidden = known;
  $("bars-key").hidden = !known;
  $("needed").textContent = "";
  if (!known) return;

  const perPerson = result.wrong_per_person;
  const groups = [
    ["Now", result.active_users],
    ["Largest group", result.limit],
    ["Wanted", wanted],
  ];
  const scale = Math.max(result.planned, ...groups.map(([, people]) => people * perPerson)) * 1.02;
  bars.append(...groups.map(([label, people]) => row(label, people, people * perPerson, result, scale)));
  $("planned").textContent = `${number.format(result.planned)} a week`;

  const needed = result.planned / wanted;
  if (needed < perPerson) {
    $("needed").textContent =
      `Opening to ${number.format(wanted)} would need ${rate.format(needed)} wrong answers per person a week. ` +
      `This week it is ${rate.format(perPerson)}.`;
  }
}

function update() {
  const week = {};
  for (const name of ["active_users", "answers", "reports", "answers_read", "found_wrong"]) week[name] = count(name);
  const plan = {
    minutes_per_week: Math.round(count("hours") * 60),
    minutes_per_report: count("minutes"),
    margin_percent: count("margin"),
  };
  const wanted = count("wanted");

  let error = "";
  let result;
  const whole = [...Object.values(week), plan.minutes_per_report, plan.margin_percent, wanted];
  if (!whole.every(Number.isSafeInteger) || !Number.isSafeInteger(plan.minutes_per_week)) {
    error = "Fill in every field with a number. Only hours can have a decimal.";
  } else if (wanted < 1 || wanted > 1_000_000 || plan.minutes_per_week > 1_000_000 || plan.minutes_per_report > 10_000) {
    error = "One of these numbers is outside what this demo handles.";
  } else {
    result = calculator.run(week, plan);
    error = result.error ?? "";
  }

  $("error").textContent = error;
  $("result").classList.toggle("stale", error !== "");
  markPreset();
  if (error) return;

  $("headline").textContent = result.headline;
  $("label").textContent = result.label;
  $("reasons").replaceChildren(
    ...result.reasons.map((reason) => {
      const item = document.createElement("li");
      item.textContent = reason;
      return item;
    }),
  );
  showBars(result, wanted);
}

async function start() {
  const { loadPyodide } = await import("./runtime/pyodide.mjs");
  calculator = await startCalculator(loadPyodide, { indexURL: new URL("runtime/", document.baseURI).href }, readFile);

  $("presets").replaceChildren(
    ...calculator.weeks.map((week) => {
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = week.name;
      button.addEventListener("click", () => {
        showWeek(week);
        update();
      });
      return button;
    }),
  );
  $("sql").textContent = calculator.sql;
  showWeek(calculator.weeks[0]);
  form.addEventListener("input", update);
  form.addEventListener("submit", (event) => event.preventDefault());
  $("fields").disabled = false;
  $("loading").hidden = true;
  $("answer").hidden = false;
  update();
}

start().catch((error) => {
  console.error(error);
  $("loading").textContent = "Python could not start in this browser. Reload the page to try again, or run the calculator from the repository.";
});
