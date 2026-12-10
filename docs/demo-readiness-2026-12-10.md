# Demo readiness on Alvaro's laptop (10 December 2026, evening)

**Status: ready for the demo with `qwen3:4b`.** All automated tests and all live acceptance checks
passed on this laptop for the three installed models. `qwen3:4b` is recommended because it was the
only model whose explanations contained no wrong figure or contradictory claim. It is also the
model Juan validated on his PC. Its cost is speed: about 20 s per recommendation here.

This report supersedes the timing part of [model-comparison.md](model-comparison.md) (morning run
on `5a6f19a`, with one run overlapped by another session). Those earlier files are kept unchanged.

## Code and environment

| Item | Value |
|---|---|
| Code under test | `main` at `7811875c3c94ae2e85438e76f4961bcce561855a` (PR #2). Application code is identical to `5a6f19a`; PR #2 only adds `.github/workflows/tests.yml`. No application code was changed for any run. |
| Branch with these reports | `alvaro/demo-readiness` (adds `docs/` and `scripts/` files only) |
| Laptop | Intel i9-13900H, 31.7 GB RAM, NVIDIA RTX 5060 Laptop GPU 8 GB (driver 610.91), Windows 11 Pro 10.0.26300, on AC power (100 %), "Balanced" power plan |
| Python | 3.13.15 in the project `.venv` (`python` on this laptop is the Microsoft Store alias: use `.\.venv\Scripts\python.exe`) |
| Packages | `ollama==0.6.5` (+ dependencies); `pip check`: no broken requirements |
| Git | 2.56.0.windows.2 |
| Ollama | 0.40.21 |
| Models installed (`ollama list`) | `qwen3:4b` (359d7dd4bcda, 2.5 GB), `qwen3:8b` (500a1f067a9f, 5.2 GB), `llama3.1:8b` (46e0c10c039e, 4.9 GB). No model was downloaded. |
| Dataset | delivered `data/sales.csv` (14 synthetic days) and `data/products.json` |

## Commands

```powershell
cd "C:\Users\Alvaro\Desktop\Malinas\IA\Final Proyect\BakePlan"
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m pip check
# Two sequential rounds, reverse order in round 2. Each model: unload all models,
# one timed warm-up (baguette 8 at 11:00, not an acceptance case), then the 18 checks.
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/run_comparison.ps1 -Tag r1 -Models 'qwen3:4b,qwen3:8b,llama3.1:8b'
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/run_comparison.ps1 -Tag r2 -Models 'llama3.1:8b,qwen3:8b,qwen3:4b'
.\.venv\Scripts\python.exe scripts/compare_models.py analyze (Get-ChildItem docs/comparison-2026-12-10/*-r?.json) --output docs/comparison-2026-12-10/summary.json
.\.venv\Scripts\python.exe scripts/token_usage.py qwen3:4b qwen3:8b llama3.1:8b --output docs/comparison-2026-12-10/token-usage.json
.\.venv\Scripts\python.exe scripts/check_python_only.py
```

`scripts/validate_live.py` was used unchanged; every report was written with `--output` to a new
file, so `docs/live-validation.json` and the earlier reports were not overwritten.

Run notes:
* Round 1: 20:48–20:55 local time. Round 2: 20:56–21:03. Nothing else used Ollama during the runs.
* A sampler of `ollama ps` and GPU memory every 10 s ([monitor-r1.txt](comparison-2026-12-10/monitor-r1.txt),
  [monitor-r2.txt](comparison-2026-12-10/monitor-r2.txt)) always showed **one** model loaded, at 100 % GPU.
  The round-1 sampler started 30 s after the qwen3:4b warm-up began (the first in-script monitor wrote to a
  wrong directory; fixed in the script).
* A first attempt at round 2 did not start (`-File` passed the model list as one string). It sent no request
  to Ollama. The script now accepts comma-separated models.

## Automated tests

`python -m unittest discover -s tests -v`: **66 tests, OK** ([unittest.txt](comparison-2026-12-10/unittest.txt)).
`pip check`: no broken requirements ([pip-check.txt](comparison-2026-12-10/pip-check.txt)).
These tests use simulated model replies for the agent/HTTP parts and real Python for the tool.

## What is Python and what is the model

* **Python calculations (no model):** `tools.recommend_batch` computes every figure on the cards. Direct calls
  give croissant 10 @ 14 → 12 / 15.07 / 6.93 / 0; croissant 2 @ 14 → 12 / 15.07 / 2.07 / 3.14; muffin 2 @ 17 →
  0 / 2.86 / 0 / 0.86; croissant 7 @ 18 → 0 / 0 / 7 / 0; croissant 4 @ 14 → 12 / 15.07 / 2.07 / 1.14.
* **Python-only clarifications (no model, no tool):** unknown product, negative stock, 14:30, missing inputs,
  the missing-hour sequence and invalid JSON types. They take about 0.00 s and are **excluded** from model latency.
  [`check_python_only.py`](../scripts/check_python_only.py) uses a client that fails if called: after
  "Should we bake more?" and "Croissants, we have 4." the agent asks only for the hour, with **0 model calls
  and 0 tool calls** ([result](comparison-2026-12-10/python-only-missing-hour.json)).
* **Connection fault (`ollama_unavailable`, ~1.0 s):** measures the connection timeout, not a model. Excluded.
* **Real model calls (11 of the 18 checks):** the model must request the tool with the right arguments, Python
  executes it, and the model writes the explanation. Only these are timed below.

## Results per model (two rounds each)

| Metric | qwen3:4b | qwen3:8b | llama3.1:8b |
|---|---|---|---|
| Acceptance checks passed | **18/18, 18/18** | 18/18, 18/18 | 18/18, 18/18 |
| Demo figures exactly as expected (all tool results) | yes | yes | yes |
| Tool requests with the expected arguments | 10/10 per round | 10/10 per round | 10/10 per round (+1 harmless repeat call for "Why…?") |
| Rejected or invalid tool requests | 0 | 0 | 0 |
| Explanations reviewed (per round) | 10 | 10 | 10 |
| …wrong figure or contradictory claim | **0** | 1 | 4 |
| …minor imprecision | 1 | 2 | 1 |
| …incomplete ("Bake 12 croissants." only) | 0 | 0 | 2 |
| Visible internal reasoning in answers | none | none | none |
| Errors / truncated answers (besides planned fault checks) | 0 | 0 | 0 |
| Identical answers round 1 vs round 2 | 18/18 | 18/18 | 18/18 |
| Warm-up, cold load (s) — r1 / r2 | 21.05 / 20.42 | 20.24 / 17.44 | 8.69 / 6.57 |
| 9 recommendation checks after warm-up: mean (s) r1 / r2 | **19.14 / 19.20** | 11.29 / 11.21 | 2.06 / 2.03 |
| …median (s) | 20.84 / 21.26 | 10.64 / 10.55 | 2.21 / 2.15 |
| …min–max (s) | 9.16–26.38 / 9.23–26.09 | 6.41–15.55 / 6.44–15.50 | 1.17–2.88 / 1.22–2.83 |
| All 11 model checks: mean (s) | 19.58 / 19.67 | 10.93 / 10.84 | 2.21 / 2.19 |
| Generated tokens for case A, warm (`token-usage.json`) | 1,188 (mostly hidden thinking) | 611 | 41 |

The 9 "recommendation checks" are the checks whose final answer reports a new tool result
(complete_form, hypothetical, return_to_actual, low/enough stock, near closing, closed, clarified hour,
recovery). The 11 model checks add the explanation follow-up and the missing-data case.

**Why qwen3:4b is slower than qwen3:8b here:** with the same prompt, qwen3:4b generated about 1,200 tokens
for case A, nearly all in Ollama's separate `thinking` field (not displayed), against ~600 for qwen3:8b and
~40 for llama3.1:8b. `/no_think` does not stop it. Speed per token is not the bottleneck.

**Juan's PC (context only, not comparable):** qwen3:4b 18/18, 9 real recommendations, 25.8–81.7 s per
successful forecasting turn ([validation.md](validation.md)). Different hardware; not a model comparison.

### Required demo cases (all three models, both rounds)

| Case | Expected | Result |
|---|---|---|
| Croissant, stock 10, 14:00 | 12 / 15.07 / 6.93 / 0 | ✔ tool result exact |
| Hypothetical stock 2 at 14:00 | 12 / 15.07 / 2.07 / 3.14, labelled hypothetical | ✔ |
| Back to actual stock | stock 10 again → 12 / 15.07 / 6.93 / 0 | ✔ |
| New conversation: "Should we bake more?" → "Croissants, we have 4." | asks for the hour, no model or tool | ✔ 0.00 s, 0 tool calls; sentinel check 0 model calls |
| Muffin, stock 2, 17:00 | batch 0 | ✔ 0 / 2.86 / 0 / 0.86 |
| Croissant, stock 7, 18:00 | 0 / 0 / 7 / 0 | ✔ |
| Ollama unreachable → recovery | error shown, no invented forecast; next request works | ✔ |
| Missing data file | error from the tool, no invented forecast | ✔ |
| Invalid data (unknown product, −1, 14:30, boolean stock) | rejected by Python | ✔ |

### Explanation review (same text in both rounds)

The acceptance script checks arguments and tool results, not wording, so every model-written answer was
read against the tool result (`reason` field included).

**qwen3:4b — 0 wrong.** Repeats the four figures. The "Why 6.93?" answer gives (10 + 12) − 15.07 = 6.93 and
4.86 + 12 − 9.93, both correct. Minor: muffin 2 @ 17 says a batch "would close at 18:00" (wording); muffin 30
@ 13 omits the 27.79 remaining demand (omission only).

**qwen3:8b — 1 wrong.** Muffin 2 @ 17: states unmet 0.86 and then "Current stock of 2 muffins will fully meet
demand by 18:00" (contradiction; this is a planned demo case). Minor: "Why 6.93?" subtracts 14:00–15:00
demand from 22 units as if the batch were already there; "Unmet demand: 0.0 (due to rounded batch size)";
"Remaining demand: 15.07 (will be met by batch)".

**llama3.1:8b — 4 wrong, 2 incomplete.** "Why 6.93?": "the 12 croissants baked … will be sold" (only 5.07
are); hypothetical: baking 12 "would meet the expected demand of 15.07" yet 3.14 unmet; muffin 30 @ 13:
"24.93 muffins left" (that is stock at 14:00; leftovers are 2.21); recovery: "expected unmet demand … is 5.14"
(it is 0). Case A and clarified hour answer only "Bake 12 croissants.".

In every case the cards and trace show the tool's numbers, not the prose.

## Browser check (live, `app.py --model qwen3:4b`, port 8501)

Real Ollama, in-app browser, after the two rounds:

| Step | Seen | Time |
|---|---|---|
| Header / notice | `Local AI · qwen3:4b`; "Planning tool connected - 14 days of synthetic sales…" | |
| Check Ollama connection | "Ollama is ready with qwen3:4b." | |
| Warm-up (form baguette 8, 11:00) | cards 48 / 53.21 / 2.79 / 0 | 28.94 s (cold) |
| New conversation → form croissant 10, 14:00 | cards 12 / 15.07 / 6.93 / 0; trace `recommend_batch - executed`, args 10/14 | 18.82 s |
| "What if we have 2 croissants?" | "Hypothetical scenario (actual inventory unchanged)"; cards 12 / 15.07 / 2.07 / 3.14; trace stock 2 | 21.49 s |
| "Back to actual stock. Should we bake more?" | trace stock 10; cards 12 / 15.07 / 6.93 / 0 | 26.73 s |
| New conversation → "Should we bake more?" → "Croissants, we have 4." | asks for all fields, then only the hour; `0s · 0 tool calls`; cards empty | 0 s |
| "It is 14:00." | args croissant/4/14; cards 12 / 15.07 / 2.07 / 1.14 | 15.67 s |
| New conversation → form muffin 2, 17:00 | cards 0 / 2.86 / 0 / 0.86; "Closing at 18:00 prevents new batches…" | 8.43 s |
| New conversation → form croissant 7, 18:00 | cards 0 / 0 / 7 / 0 | 10.05 s |
| Chat "At 14:00, we have -1 croissants…" | "Stock must be a non-negative integer…", 0 tool calls, cards empty | 0 s |
| Recovery: "It is 14:00 and we have 10 croissants…" | cards 12 / 15.07 / 6.93 / 0 | 24.93 s |
| New conversation, then "Why?" | conversation, cards and trace cleared; asks for all fields (memory cleared) | 0 s |

Not checked visually: **Export conversation** (it downloads a file) and the Ollama-down message in the
browser (checked over HTTP by `ollama_unavailable` + `recovery_after_unavailable` in all six runs).

## Issues found

No application failure was reproduced, so **no application code was changed**. Alvaro's tool and its
contract are unchanged.

1. *Cosmetic, `index.html` (Juan's file), reported, not changed:* while a request is running, the trace
   reads "0 calls in latest response — The model did not request a tool for this response." for ~20 s,
   because `sendMessage` calls `renderTrace([])` before the answer arrives. It corrects itself when the answer
   arrives. Suggested fix for Juan: show "Waiting for the model…" in the trace while busy. For the demo: open
   the trace after the answer appears.
2. *Model wording (qwen3:8b, llama3.1:8b):* see the review above; reason not to switch models.
3. *Latency:* qwen3:4b spends most of its time on hidden thinking (~20 s per answer here). Acceptable for the
   demo if announced; the cards appear with the answer.
4. *Measurement scripts:* the first runner version wrote its monitor to a wrong folder and mis-parsed the
   model list; both fixed before the reported runs were used (see run notes).

## Start command for this laptop

```powershell
cd "C:\Users\Alvaro\Desktop\Malinas\IA\Final Proyect\BakePlan"
git switch main
.\.venv\Scripts\python.exe app.py --model qwen3:4b
```

Before presenting: open Ollama, run **Check Ollama connection**, do one warm-up with the form
(baguette, 8, 11:00 — ~29 s cold), then **New conversation**. Ollama unloads an idle model after 5 minutes,
so warm up again if more than 5 minutes pass before the first live question. Do not run other Ollama
models or clients at the same time (8 GB GPU). Never show these reports as a live run.

## Limitations

* One laptop, two rounds per model, temperature 0 (answers were identical across rounds, so the explanation
  review is effectively one sample per prompt). Not a benchmark.
* Times include the local HTTP server and agent overhead; they vary with GPU thermals and power settings.
* The model checks use 14 synthetic days; figures are a historical-average heuristic, not real demand.
* The explanation review is a manual reading by one reviewer, with automated number flags as hints.
* Juan's PC timings come from different hardware and are context only.

## Files

* Live reports: `comparison-2026-12-10/{qwen3-4b,qwen3-8b,llama3-1-8b}-r{1,2}.json` (+ `-warmup.json` each)
* Analysis: [summary.json](comparison-2026-12-10/summary.json), [token-usage.json](comparison-2026-12-10/token-usage.json)
* Python-only check: [python-only-missing-hour.json](comparison-2026-12-10/python-only-missing-hour.json)
* Monitors: [monitor-r1.txt](comparison-2026-12-10/monitor-r1.txt), [monitor-r2.txt](comparison-2026-12-10/monitor-r2.txt)
* Scripts: `scripts/run_comparison.ps1`, `scripts/compare_models.py`, `scripts/token_usage.py`, `scripts/check_python_only.py`
