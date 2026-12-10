# Model comparison (exploratory, Alvaro's laptop)

**Status:** exploratory comparison of three models on one laptop, 10 December 2026. It is not a
benchmark and gives no latency guarantee. The demo will run on **Juan's PC**. Times measured there are
listed only as a separate reference and are **not** comparable with the times measured on this laptop.

> **Correction (second version of this file).** The first version said that one chat ran every test,
> that `qwen3:4b` was not installed on this laptop, and that the cause of the slow qwen3:8b round 1 was
> unknown. None of this was correct. A second Claude session was validating `qwen3:4b` on the same
> laptop and in the same checkout at the same time. Its manual checks overlapped qwen3:8b round 1
> (11:42–11:52). On an 8 GB GPU, Ollama then swaps models, which explains the slow times. That session
> reports the same overlap in [laptop-validation-alvaro.md](laptop-validation-alvaro.md). As a result,
> **the timings of qwen3:8b round 1 are invalid**. Its answers are kept and still reviewed, because
> sharing the GPU changes speed, not the tool results.

> **Update (10 December 2026, evening).** This laptop may now be the demo machine. A clean, sequential
> re-run of all three models (two rounds, separate warm-up, `main` at `7811875`) is in
> [demo-readiness-2026-12-10.md](demo-readiness-2026-12-10.md). It confirms the choice of `qwen3:4b` and
> replaces the timings below. This file is otherwise kept as written.

## Set-up

| Item | Value |
|---|---|
| Code | `main` at `5a6f19a` for every run (no code changes for any model) |
| Checks | the same 18 checks of `scripts/validate_live.py` (real Ollama, local HTTP app, real tool) |
| Dataset | delivered `data/sales.csv` (14 synthetic days) and `data/products.json` |
| Laptop | Intel i9-13900H, NVIDIA RTX 5060 Laptop GPU 8 GB, 32 GB RAM, Windows 11, on AC power |
| Software | Ollama 0.40.21, project `.venv` with Python 3.13.15 and `ollama==0.6.5` |
| Models | `qwen3:4b` (359d7dd4bcda), `qwen3:8b` (500a1f067a9f), `llama3.1:8b` (46e0c10c039e) |

Runs used here (local times):

| Run | Time | Conditions |
|---|---|---|
| qwen3:8b round 1 | 11:42–11:52 | Cold start, but **overlapped another session's qwen3:4b checks**. Answers valid, timings invalid. |
| llama3.1:8b round 1 | 11:52:02–11:52:36 | Cold start. Ollama was empty before the run, and the times match round 2. |
| qwen3:8b round 2 | 11:53:53–11:56:06 | Cold start, monitored: only qwen3:8b loaded, 100 % GPU. |
| llama3.1:8b round 2 | 11:56:12–11:56:49 | Cold start, monitored: only llama3.1:8b loaded, 100 % GPU. |
| qwen3:4b | 12:05:04–12:08:35 | Run by the other session after its manual checks, so the model may already have been loaded. Its report states that Ollama was otherwise idle. One run only. |

No run overlapped another model except qwen3:8b round 1. During rounds 2, a GPU and `ollama ps`
monitor sampled every 10 s and always showed exactly one model loaded.

## Which checks measure the model

Of the 18 checks, **11 use the model**: the 10 model-requested tool executions or explanations, and
the missing-data case, where the model requests the tool and Python reports the file error. The
other 7 are not model performance and are **excluded from the timing statistics**:

* **Python-only clarifications (about 0.00 s):** unknown product, negative stock, partial hour,
  missing inputs, the reported missing-hour bug, and invalid JSON type. These were identical for every
  model.
* **Connection fault (about 1.0 s):** Ollama unavailable. This measures the connection timeout, not
  the model.

## Results on this laptop

| Metric | qwen3:4b | qwen3:8b | llama3.1:8b |
|---|---|---|---|
| Runs | 1 | 2 | 2 |
| Checks passed (script) | 18/18 | 18/18, 18/18 | 18/18, 18/18 |
| Executed tool calls with the expected arguments | 10/10 | 10/10 per run | 11/11 per run ¹ |
| Rejected or invalid tool requests | 0 | 0 | 0 |
| Tool results equal to a direct Python call | all | all | all |
| Model-written explanations reviewed, per run | 10 | 10 | 10 |
| …correct (may omit a figure) | 9 | 7 (run 1), 6 (run 2) | 4 |
| …minor imprecision | 1 | 2 (run 1), 3 (run 2) | 0 |
| …wrong figure or contradictory claim | **0** | 1 | **4** |
| …only "Bake 12 croissants." (no figures) | 0 | 0 | 2 |
| Errors or truncated answers (other than the planned fault checks) | 0 | 0 | 0 |
| Same answers in both runs | n/a | 4 of 11 | 11 of 11 |
| Model-using checks: mean (s) | 19.06 | 11.80 ² | 2.82 / 2.98 |
| …median (s) | 19.21 | 11.92 ² | 2.29 / 2.31 |
| …max (s) | 30.74 | 20.13 ² | 6.69 / 8.35 |
| Total time of the 18 checks (s) | 210.7 | 132.8 ² | 33.8 / 37.0 |

¹ llama3.1:8b executed the tool again for the explanation question "Why are there 6.93 leftovers?"
(same arguments). This is unnecessary but harmless. Both qwen3 models answered it from the previous result.

² Round 2 only. Round 1 timings are invalid (see the correction above). An earlier informal run of
qwen3:8b on this laptop, with the same commit and with Ollama free, gave a similar median of 12.39 s.

On this laptop, qwen3:4b was slower than qwen3:8b. These measurements do not show why: hidden reasoning
was not measured, and the qwen3:4b run followed a different session's procedure.

### Reference only: Juan's PC (not comparable in time)

`qwen3:4b` passed 18/18, with 10/10 correct tool calls. Its successful forecasting turns took
25.83–81.73 s (mean 53.40 s; mean of the 11 model-using checks 49.18 s). The explanations reviewed with the
same method had no wrong figures. One answer rounded 3.14 unmet to "3 customers", which is
reasonable. See [validation.md](validation.md) and [live-validation.json](live-validation.json).

### Explanation review

The script checks the tool arguments and results, **not the wording of the explanation**. Every
model-written answer was therefore read and compared with the tool result. The `missing_data_live_model`
text is produced by the agent's Python guard and is not counted.

**qwen3:4b.** The answers are short and structured, and they repeat the four figures exactly: batch,
remaining demand, leftovers and unmet demand. The only imprecise one: `muffin, 2, 17:00` begins "No more
muffins needed" although 0.86 demand stays unmet. The figures in that same answer are correct.

**qwen3:8b.** The figures are almost always correct, but the wording changes between runs.
* Contradiction (both runs): `muffin, 2, 17:00`. The answer states unmet demand 0.86 but then says the
  current stock "will fully meet demand".
* Minor imprecisions:
  * "demand will peak after the batch is available" (run 1);
  * "covering demand from 14:00 to 18:00" (run 1; the batch only serves 15:00–18:00);
  * "15.07 (3.14 unmet before 15:00, 9.93 after 15:00)", which is not a correct split of 15.07 (run 2);
  * "15.07, but only 12 will be produced" (run 2; unmet demand is 0);
  * "(due to rounded batch size)" (run 2).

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

The demo runs on Juan's PC, so the choice is **`qwen3:4b`**, the model already validated there
(18/18). On this laptop it was also the model that best respected the calculated figures: 0 wrong
statements, against 1 per run for qwen3:8b and 4 per run for llama3.1:8b. All three models made
equally reliable tool calls, so faithful explanations decide the choice.

Its cost is speed: about 50 s per model answer on Juan's PC, and about 19 s on this laptop.
Recommendations for the presentation:
* run one warm-up question before starting;
* run no other Ollama model or client at the same time (on this laptop, sharing the GPU made answers
  several times slower);
* keep the tool trace and cards visible while the explanation is generated.

Switching models the day before the demo is not recommended. qwen3:8b and llama3.1:8b have not been
tested on Juan's PC, and llama3.1:8b's speed does not make up for its wrong figures.

## Raw reports (unchanged)

* [live-validation-alvaro.json](live-validation-alvaro.json): qwen3:4b (run by the other session; see [laptop-validation-alvaro.md](laptop-validation-alvaro.md))
* [live-validation-alvaro-qwen3-8b.json](live-validation-alvaro-qwen3-8b.json): qwen3:8b round 1 (answers valid, timings invalid)
* [live-validation-alvaro-qwen3-8b-run2.json](live-validation-alvaro-qwen3-8b-run2.json): qwen3:8b round 2
* [live-validation-alvaro-llama31-8b.json](live-validation-alvaro-llama31-8b.json): llama3.1:8b round 1
* [live-validation-alvaro-llama31-8b-run2.json](live-validation-alvaro-llama31-8b-run2.json): llama3.1:8b round 2

Command used for each report (`-run2` names for round 2):

```powershell
.\.venv\Scripts\python.exe scripts/validate_live.py --model qwen3:8b --output docs/live-validation-alvaro-qwen3-8b.json
.\.venv\Scripts\python.exe scripts/validate_live.py --model llama3.1:8b --output docs/live-validation-alvaro-llama31-8b.json
```
