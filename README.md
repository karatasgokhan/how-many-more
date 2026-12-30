# How many more

**[Try it in your browser](https://karatasgokhan.github.io/how-many-more/)**, with no setup. The page starts Python in your browser and sends nothing you type.

An internal AI assistant works for 40 people and management wants to open it to 400. This calculator says how many people it can open to next, based on how many wrong answers the team can look into and reply to in a week.

The counting is written in **SQL** and the decision in **Python**. The page runs the same two files in the browser with [Pyodide](https://pyodide.org), so there is no server and no second version of the calculation.

It accompanies the article [Work out your fix capacity before rolling out an AI assistant](https://gokhankaratas.com/en/blog/enterprise-ai-trust), also available [in Turkish](https://gokhankaratas.com/tr/blog/enterprise-ai-trust). The idea is a proposal to try, not a method proven in a real rollout. All sample data is fictional.

![The calculator for a week in which people stopped reporting: 52 people, room to grow, with a note that reports alone would have allowed 280](docs/screenshot.png)

## The calculation

| Step | Example |
| --- | --- |
| Wrong answers per person = wrong answers in a week / people who used it | 12 / 40 = 0.3 |
| Capacity = time set aside / time per report | 600 min / 20 min = 30 |
| Largest group = 70% of capacity / wrong answers per person | 21 / 0.3 = 70 people |

At the same rate 400 people would send 120 reports a week. Opening to 400 would need about 0.05 wrong answers per person, or more time.

70 percent leaves room for bad weeks. It is a starting point, not a measured value, and you can change it.

## When people stop reporting

Fewer reports make the largest group bigger, even if the assistant did not get better. So someone also reads a random sample of the week's answers, reported or not:

```
wrong answers per person = (wrong in sample / answers read) * (all answers / people who used it)
```

The calculator uses the larger of the two figures. With 3 reports from 40 people, reports alone would allow 280 people. If 4 of 50 sampled answers are wrong, about 16 of all 200 answers are wrong, and the limit is 52.

| Result | When |
| --- | --- |
| Room to grow | The limit is above the current group, and a sample was read |
| Not checked yet | The number rests on reports alone, or the clean sample was too small |
| No room to grow | The limit is at or below the current group |
| Keep the group as it is | No reports, and no mistakes found in a sample. There is nothing to calculate from |

A clean sample is too small when it could still hide enough wrong answers to fill the planned time with today's group. The cut-off is the highest wrong rate that would give a clean sample 5 times in 100. For 50 answers that is about 6 percent, for 5 answers about 45 percent.

## Run the calculator

You need Python 3.11 or newer and nothing else.

```sh
python3 python/sample_data.py sample.db
python3 python/calculator.py sample.db --week 2027-01-18 --hours 10 --minutes 20
```

```
Largest group: 52 people (room to grow)
Wrong answers per person per week: 0.40
Planned capacity: 21 of 30 reports a week
- You have 40 now, so there is room for 12 more.
- 4 wrong in a sample of 50 means about 16 in all 200 answers, against 3 reported. The sample shows more, so the sample is used.
- Reports alone would have allowed 280.
```

To use your own data, build a SQLite file with these tables. The calculator opens it read only.

```sql
answers(id, user_id, created_at)
reports(id, answer_id, created_at)
reviews(answer_id, is_wrong)       -- the random sample, is_wrong is 0 or 1
```

Times are text like `2027-01-18 09:30:00`. This picks 50 answers to read:

```sql
SELECT id FROM answers
WHERE created_at >= '2027-01-18' AND created_at < '2027-01-25'
ORDER BY random() LIMIT 50;
```

## Run the page

You also need Node.js 22 or newer.

```sh
npm install
npm start
```

Then open <http://127.0.0.1:8000>. The page turns the numbers you type into rows in a small SQLite database in the tab and runs `limit.sql` on them. Nothing you type leaves the browser. The first visit downloads about 6 MB, most of it the Python runtime.

## Limits

- The limit counts people who use the assistant in a week. If only some of the people you open to use it, the real load is lower.
- It assumes new people ask as much, and hit wrong answers as often, as the current group. A new department can break that, so calculate again every week.
- A sample is an estimate. 4 wrong in 50 could easily have been 2 or 7, and the calculator does not show that range.
- Reports about answers that turn out to be right still take time. They are counted when reports are the larger figure, but not added to the sample.
- Reading the sample takes time too. Leave it out of the hours you enter.
- Every wrong answer is treated as equally serious and equally slow to look into.

## Project layout

```
python/limit.sql        counts one week and does the division
python/calculator.py    decides whether the number can be used, and the command line
python/sample_data.py   fictional weeks
python/page.py          passes numbers between the page and the calculator
web/                    the page
scripts/build.mjs       copies the page, the Python files and Pyodide into dist/
```

## Tests

```sh
npm install
npm test
```

The Python tests also run alone with `python3 -m unittest discover test`. The second set runs the page's Python and SQL inside Pyodide, the runtime the browser uses.

## License

MIT. Pyodide is a separate project under the [MPL 2.0](https://github.com/pyodide/pyodide/blob/main/LICENSE).
