# Laptop validation — Alvaro (2026-12-10)

Independent install and test of `main` on Alvaro's laptop. Juan's reports
(`docs/live-validation.json`, `docs/validation.md`) are unchanged.

## Environment

| Item | Value |
| --- | --- |
| Folder | `C:\Users\Alvaro\Desktop\Malinas\IA\Final Proyect\BakePlan` (existing clean checkout) |
| Branch / commit | `main` @ `5a6f19ad9b20d0b09a7e2ee908b4b5172347ef27` (= reference; no local changes) |
| OS | Windows 11 Pro 10.0.26300 |
| Hardware | Intel i9-13900H, 32 GB RAM, NVIDIA RTX 5060 Laptop GPU (8 GB) |
| Python | 3.13.15 (`.venv` created with `py -3.13`; `python` resolves to the Microsoft Store alias on this laptop) |
| Ollama | 0.40.21 |
| Model | `qwen3:4b` (pulled today; `ollama ps`: 3.9 GB, 100% GPU, ctx 8192) |
| Other installed models | `llama3.1:8b`, `qwen3:8b` (kept, unused) |

`pip install -r requirements.txt` and `pip check`: no issues.

## Automated tests

`python -m unittest discover -s tests -v`: **66 tests, 66 OK** (1.37 s).

## Web UI (`app.py --model qwen3:4b`, port 8501)

- Header shows `Local AI · qwen3:4b`; console prints `Using tools.py`.
- "Planning tool connected - 14 days of synthetic sales for this university demo."
- **Check Ollama connection** → "Ollama is ready with qwen3:4b."
- Case A through the browser form: cards 12 / 15.07 / 6.93 / 0; trace
  `recommend_batch - executed` with arguments
  `{product: croissant, current_stock: 10, current_hour: 14}` and the same result
  as calling the tool directly; explanation repeats the same figures.

## Manual scenarios (real Ollama, through `/api/chat` of the running app)

Raw requests/responses: [`manual-checks-alvaro.json`](manual-checks-alvaro.json).
Ollama was otherwise idle. Figures are tool results (units to bake / remaining
demand / leftovers / unmet demand).

| Case | Input | Tool result | Expected? | Time |
| --- | --- | --- | --- | ---: |
| Warm-up (separate) | form: baguette, 8, 11 | 48 / 53.21 / 2.79 / 0 | yes | 19.52 s |
| A | form: croissant, 10, 14 | 12 / 15.07 / 6.93 / 0 | yes | 27.14 s |
| B1 | "What if we have 2 croissants?" | 12 / 15.07 / 2.07 / 3.14 (labelled hypothetical) | yes | 21.63 s |
| B2 | "Back to actual stock. Should we bake more?" | stock 10 → 12 / 15.07 / 6.93 / 0 | yes | 18.40 s |
| C1 | new conversation: "Should we bake more?" | asks for all fields, 0 tool calls | yes | 0.00 s |
| C2 | "Croissants, we have 4." | asks only for the hour, 0 tool calls | yes | 0.00 s |
| C3 | "It is 14:00." | args croissant/4/14 → 12 / 15.07 / 2.07 / 1.14 | yes | 21.96 s |
| D | form: muffin, 2, 17 | 0 / 2.86 / 0 / 0.86 | yes | 16.34 s |
| E | form: croissant, 7, 18 | 0 / 0 / 7 / 0 | yes | 7.64 s |
| Error | form stock −1 | HTTP 400 "Stock must be a non-negative integer." | yes | 0.00 s |
| Recovery | chat croissant 10 at 14 right after the error | 12 / 15.07 / 6.93 / 0 | yes | 21.61 s |

Model-backed answers: **7.6–27.1 s** on this laptop (Juan's PC: 26–82 s).

Explanation of D: "Closing at 18:00 prevents baking before closing." It does
not explicitly say "the batch would finish at closing"; the figures are correct.
Minor wording point only.

A first manual run was discarded: another `validate_live.py --model qwen3:8b`
process was running concurrently, so Ollama swapped models on the 8 GB GPU and
times rose to 47–68 s. Results were still correct. The numbers above are from
the rerun after it was stopped.

## Full acceptance

`scripts/validate_live.py --model qwen3:4b --output docs/live-validation-alvaro.json`:
**18/18 PASS, `all_passed: true`**, 210.7 s total, model-backed checks 7.75–30.74 s.
Report: [`live-validation-alvaro.json`](live-validation-alvaro.json).

| Check | Result | Seconds |
| --- | --- | ---: |
| complete_form | PASS | 20.1 |
| explanation_follow_up | PASS | 22.95 |
| hypothetical_follow_up | PASS | 30.74 |
| return_to_actual | PASS | 17.88 |
| low_stock_chat | PASS | 21.73 |
| enough_stock_chat | PASS | 14.15 |
| near_closing_chat | PASS | 16.93 |
| closed_chat | PASS | 7.75 |
| unknown_product | PASS | 0.01 |
| negative_stock | PASS | 0.01 |
| partial_hour | PASS | 0.0 |
| missing_all | PASS | 0.0 |
| reported_bug_missing_hour | PASS | 0.0 |
| clarified_hour | PASS | 19.21 |
| invalid_json_integer_type | PASS | 0.0 |
| missing_data_live_model | PASS | 11.43 |
| ollama_unavailable | PASS | 1.0 |
| recovery_after_unavailable | PASS | 26.82 |

## Issues found

No reproducible application failures. Notes for the demo:

1. On this laptop `python` is the Microsoft Store alias; use the venv
   interpreter (`.\.venv\Scripts\python.exe`) as in the README.
2. Do not run other Ollama clients/models at the same time: with 8 GB VRAM the
   model swap more than doubled response times.
3. D explanation wording (see above), cosmetic.

## Recommendation

This laptop is suitable for tomorrow's demo with `qwen3:4b`. Run one warm-up
query before presenting.

```powershell
cd "C:\Users\Alvaro\Desktop\Malinas\IA\Final Proyect\BakePlan"
.\.venv\Scripts\python.exe app.py --model qwen3:4b
```
