# bunq Expense Tracker

[![tests](https://github.com/Katanquestria/bunq-expense-tracker/actions/workflows/tests.yml/badge.svg)](https://github.com/Katanquestria/bunq-expense-tracker/actions/workflows/tests.yml)

Turns a [bunq](https://www.bunq.com/) bank export into categorized monthly spending, checks the total
against the bank balance to the cent, and writes a clean Excel file. It runs locally, so the bank data
never leaves the computer.

**[Live demo](https://bunq-expense-tracker.onrender.com/#demo)** on synthetic sample data (free hosting:
the first load after a quiet spell can take about a minute).

![The start page: what the tool does, in five steps](docs/hero.png)

## Why

Tracking expenses by copying amounts from the banking app into Excel by hand kept producing mistakes,
and tracking them down took 30–60 minutes. This tool reads the bank's own CSV export instead, so no
number is ever typed, and proves the result is complete by comparing it with the balance the bank shows.

## What it does

- **Reads bunq CSV exports**, including German amounts like `1.000,00`, with exact decimal arithmetic.
- **Categorizes** every transaction into 13 categories using editable rules (`"lidl"` → Groceries). Whatever
  no rule covers is listed by merchant; one click picks a category and saves it as a new rule.
- **Checks the balance:** the sum of all transactions must equal what the bank app shows, so a missing or
  duplicated transaction can't go unnoticed.
- **Monthly overview:** money out per month, where it went (spending, transfers, not yet categorized),
  income, and what was left over. Refunds cancel the purchase they belong to.
- **Exports to Excel**, rebuilt from the raw export every time, so no stored number can drift.
- **New exports by drag and drop**, with a warning if the new file covers less time than the old one.

![Monthly overview: money out, where it went, and the month's transactions](docs/monthly-overview.png)

## Measuring how well the rules work

Rules are simple, so the question is how often they're right on transactions they've never seen.
To answer that honestly:

1. A seeded random sample of 150 real transactions was labeled by hand, **blind** (without seeing what the
   rules said), and saved with a stable key per transaction.
2. Those transactions were used while writing the rules, so their score is optimistic. For an honest score,
   the rules were **frozen** before a newer export arrived, and all 45 transactions in it after the cutoff
   date were labeled blind as well.
3. "Uncategorized" counts as *no answer*, not as a wrong answer, so coverage (how often a rule answers)
   and precision (how often an answer is right) are reported separately.

| | Coverage | Precision | Accuracy |
|---|---|---|---|
| First 35 rules, on the 150 labels they were written from | 72.0 % | 88.9 % | 64.0 % |
| Frozen rules, on 45 **unseen** transactions | **88.9 %** | **82.5 %** | **73.3 %** |

What the unseen mistakes showed:

- **All 5 unanswered transactions were new merchants.** No name-based rule can know a shop it hasn't seen,
  which is why uncovered merchants are surfaced for a one-click decision instead of being guessed.
- **All 7 wrong answers came from one changed convention** (how payments to people are categorized),
  not from bad rules. The rules followed the old convention; the labels the new one.
- 45 transactions is a small sample: one mistake moves precision by about 2.5 points, so the honest
  reading is "roughly 80–90 %".

The evaluation scripts run on private data, so they aren't in this repository; the metric code is in
[`logic/evaluation.py`](logic/evaluation.py) and [`logic/labels.py`](logic/labels.py).

## Design choices

- **Bank data never leaves the computer.** No cloud service or AI model sees it. An LLM categorizer for
  unknown merchants was planned and then dropped, because it would have sent people's names from
  transfers to an external API, and masking names reliably is itself error-prone.
- **Plain code for anything with one right answer.** Amounts are `Decimal`, never floats. The server sends
  money to the browser as exact strings; the browser only formats it.
- **Raw data stays raw.** The export is never edited. Rules and per-transaction choices are stored
  separately and everything is recomputed on every request.
- **Unknown money is shown, not guessed.** Every euro that leaves the account is counted in one of three
  groups (spending, transfers, not categorized yet), and the groups always add up to the total.
- **A crash beats a wrong number.** An unknown category, a malformed amount or an invalid rule stops the
  run instead of slipping through.
- **Rules know their direction.** A rule made from an outgoing payment only matches outgoing payments, so
  paying someone back can't turn the money they send you into the same category.

## Tech

Python 3.11+ · FastAPI · openpyxl · plain HTML, CSS and JavaScript (no framework, no build step,
hand-built charts with light and dark mode) · pytest · GitHub Actions

## Run it

```bash
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn api.main:app
```

Open <http://127.0.0.1:8000/#demo>. The demo runs on 613 synthetic transactions
(made by [`demo/generate_sample_data.py`](demo/generate_sample_data.py), seeded so they're the same every
time). Categorizing works in the demo too, but nothing is saved.

**With your own bunq export:** put the CSV in `data/raw/` and create `data/rules.json` (it can start as
`[]`). A "My data" switch appears; choices made there are saved to `data/`, which is gitignored.

```json
[
  {"pattern": "lidl", "category": "Groceries"},
  {"pattern": "employer gmbh", "category": "Income", "direction": "in"}
]
```

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

53 tests cover reading the export, transaction keys, the balance check, rules, the evaluation metrics,
the money-out and refund logic, the income cut-off, categorizing, and every API endpoint including
uploads. They run only on the synthetic sample and small hand-made examples, and GitHub Actions runs them
on every push. The suite itself was checked by deliberately breaking the code in ten places and
confirming the tests catch each one.

## Project structure

```
logic/   core: reading exports, keys, balance, rules, categorizing, labels, evaluation, Excel
api/     web server (FastAPI): report numbers, categorizing by hand, uploads
web/     the page: index.html, styles.css, app.js
demo/    synthetic sample data and its generator
tests/   pytest suite
```

---

Not affiliated with bunq.
