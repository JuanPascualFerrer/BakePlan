# Model comparison (exploratory, Alvaro's laptop)

**Status:** exploratory comparison on one laptop, two runs per model, 10 December 2026.
This is not a benchmark and gives no latency guarantee. Juan's `qwen3:4b` results come from a
different PC and are listed only as a separate reference: their times are **not** comparable with
the times measured here.

## Set-up (identical for every model)

| Item | Value |
|---|---|
| Code | `main` at `5a6f19a` (no code changes for any model) |
| Checks | the same 18 checks of `scripts/validate_live.py` (real Ollama, local HTTP app, real tool) |
| Dataset | delivered `data/sales.csv` (14 synthetic days) and `data/products.json` |
| Laptop | Intel i9-13900H, NVIDIA RTX 5060 Laptop GPU 8 GB, 32 GB RAM, Windows 11, on AC power |
| Software | Ollama 0.40.21, project `.venv` with Python 3.13.15 and `ollama==0.6.5` |
| Models | `qwen3:8b` (500a1f067a9f), `llama3.1:8b` (46e0c10c039e). `qwen3:4b` is not installed here and was not downloaded. |
| Procedure | One chat ran every run, one after the other and never in parallel. Before each run, all models were unloaded (`ollama stop`, `ollama ps` empty), so every run starts cold. Order: qwen3:8b, llama3.1:8b (round 1), then the same again (round 2). |

Round 2 also logged GPU and `ollama ps` every 10 s. Both models ran 100 % on the GPU (6.2 GB and
5.8 GB). GPU use was about 97 %, and only the normal laptop power cap was active.

## Which checks measure the model

Of the 18 checks, **11 use the model**: the 10 model-requested tool executions or explanations, and
the missing-data case, where the model requests the tool and Python reports the file error. The
other 7 are not model performance and are **excluded from the timing statistics**:

* **Python-only clarifications (about 0.00 s):** unknown product, negative stock, partial hour,
  missing inputs, the reported missing-hour bug, and invalid JSON type. These were identical for
  both models.
* **Connection fault (about 1.0 s):** Ollama unavailable. This measures the connection timeout, not
  the model.

## Results

| Metric | qwen3:8b, run 1 | qwen3:8b, run 2 | llama3.1:8b, run 1 | llama3.1:8b, run 2 |
|---|---|---|---|---|
| Checks passed (script) | 18/18 | 18/18 | 18/18 | 18/18 |
| Executed tool calls with the expected arguments | 10/10 | 10/10 | 11/11 ¹ | 11/11 ¹ |
| Rejected or invalid tool requests | 0 | 0 | 0 | 0 |
| Tool results equal to a direct Python call | all | all | all | all |
| Explanations reviewed (model-written) | 10 | 10 | 10 | 10 |
| …correct (may omit a figure) | 7 | 6 | 4 | 4 |
| …minor imprecision | 2 | 3 | 0 | 0 |
| …wrong figure or contradictory claim | 1 | 1 | 4 | 4 |
| …only "Bake 12 croissants." (no figures) | 0 | 0 | 2 | 2 |
| Errors or truncated answers (other than the planned fault checks) | 0 | 0 | 0 | 0 |
| Model-using checks: mean (s) | 48.74 ² | 11.80 | 2.82 | 2.98 |
| …median (s) | 51.62 ² | 11.92 | 2.29 | 2.31 |
| …max (s) | 101.30 ² | 20.13 | 6.69 | 8.35 |
| …mean without the first, cold-load check (s) | 51.57 ² | 10.96 | 2.44 | 2.44 |
| Total time of the 18 checks (s) | 538.8 | 132.8 | 33.8 | 37.0 |

¹ llama3.1:8b executed the tool again for the explanation question "Why are there 6.93 leftovers?"
(same arguments). This is unnecessary but harmless. qwen3:8b answered it from the previous result.

² This qwen3:8b run was much slower than the second run and than an earlier informal run on the same
laptop and commit (mean 12.70 s, median 12.39 s, max 26.73 s). The answers were of similar length.
No GPU monitor was running during that run, so **the cause is unknown**. We report it rather than
discard it: it shows that qwen3:8b latency on this laptop can occasionally be several times higher.

**Reference only (different PC):** Juan's `qwen3:4b` passed 18/18. Its successful forecasting turns
took 25.83–81.73 s (mean 53.40 s); see [validation.md](validation.md).

### Explanation review

The script checks the tool arguments and results, **not the wording of the explanation**. Every
model-written answer was therefore read and compared with the tool result. The `missing_data_live_model`
text is produced by the agent's Python guard and is not counted.

**qwen3:8b.** The figures are almost always correct and the answers are short and structured. The
wording changes between runs: 7 of the 11 answers differed between round 1 and round 2.
* Contradiction (both runs): `muffin, 2, 17:00`. The answer states unmet demand 0.86 but then says the
  current stock "will fully meet demand".
* Minor imprecisions:
  * "demand will peak after the batch is available" (run 1);
  * "covering demand from 14:00 to 18:00" (run 1; the batch only serves 15:00–18:00);
  * "15.07 (3.14 unmet before 15:00, 9.93 after 15:00)", which is not a correct split of 15.07 (run 2);
  * "15.07, but only 12 will be produced" (run 2; unmet demand is 0);
  * unclear notes such as "(due to rounded batch size)" (run 2).

**llama3.1:8b.** The answers were identical in both runs. It is fast, but four answers contain wrong
figures or claims:
* "Why are there 6.93 leftovers?": it says 5.07 of demand "is not met" (unmet is 0) and invents a 2.07
  in the leftovers calculation;
* stock 2: it says there is a "shortfall of 5.14" before 15:00 (the shortfall is 3.14) and that the batch
  "will meet" all 15.07;
* muffins 30 at 13:00: it reports "24.93 muffins left" (that is the stock at 14:00; leftovers at
  closing are 2.21);
* "Try again": it adds "expected unmet demand ... is 5.14" (it is 0).

Two answers are only "Bake 12 croissants.", although the prompt asks for all four figures.

In every case the web cards show the tool's numbers, not the model's prose. A wrong explanation is
still visible to the audience.

## Choice for the demo

On this laptop, **`qwen3:8b`** is the better choice for a demo where the audience reads the
explanations. Tool calls were equally reliable (all correct for both models). The difference is in
respecting the figures: qwen3:8b made 1 contradictory statement per run against llama3.1:8b's 4 wrong
statements and 2 figure-free answers. Its typical response time in run 2 (median about 12 s) is
acceptable for a live demo. Run 1 shows that slow responses (up to 101 s) can happen, so: warm the
model up before presenting, keep the tool trace and cards visible, and avoid the 17:00 muffin case
or point out the contradiction if it appears.

`llama3.1:8b` would only be preferable if speed mattered more than the explanation text (about 2 s per
answer). Its numeric errors make it a poor fit for a project whose point is that the model must not
invent figures.

These conclusions apply to this laptop. Whichever laptop is used for the presentation must be checked
again with `scripts/validate_live.py` and the chosen model.

## Raw reports (unchanged)

* [live-validation-alvaro-qwen3-8b.json](live-validation-alvaro-qwen3-8b.json): round 1
* [live-validation-alvaro-qwen3-8b-run2.json](live-validation-alvaro-qwen3-8b-run2.json): round 2
* [live-validation-alvaro-llama31-8b.json](live-validation-alvaro-llama31-8b.json): round 1
* [live-validation-alvaro-llama31-8b-run2.json](live-validation-alvaro-llama31-8b-run2.json): round 2

Command used for each report (same for both models; `-run2` names for round 2):

```powershell
.\.venv\Scripts\python.exe scripts/validate_live.py --model qwen3:8b --output docs/live-validation-alvaro-qwen3-8b.json
.\.venv\Scripts\python.exe scripts/validate_live.py --model llama3.1:8b --output docs/live-validation-alvaro-llama31-8b.json
```
