# Integration validation and presentation runbook

Validation date: 10 December 2026. Target presentation: 11 December 2026,
15 minutes. Code, interface and technical documentation are in English.

## Environment and provenance

- Windows, Python 3.15.0, `ollama==0.6.5` Python client.
- Only `qwen3:4b` was installed on Juan's PC. No models were downloaded.
- `alvaro/tools` at `e582787` was reviewed and merged without changing the
  public tool contract, forecasting implementation or dataset.
- The dataset has 420 rows: 14 synthetic days, three products, ten hours/day.
- The original ZIP directory was preserved. Work is in the separate
  `BakePlan-integration` Git checkout on `juan/agent-integration`.

## Automated checks (no running Ollama required)

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m pip check
```

66 tests passed after integration and the context regressions. Main supplied
13 agent, contract and HTTP tests; adding Alvaro's 27 tool tests gave an initial
merged baseline of 40, followed by 26 added regressions. Of the 66 final tests,
27 are Alvaro's tool tests and 39 cover orchestration, context, contract and HTTP.
The latter use simulated model replies or fault injection and do not prove
live model tool calling. `pip check` found no broken requirements.

The regression reproduces `Should we bake more?` followed by `Croissants, we
have 4.` with a simulated client prepared to invent hour 10. Python asks for
the hour without contacting that client or executing the tool. A later explicit
hour completes the context. Other regressions check stock 10 versus hour 10,
partial hours, invalid types, contradictory arguments and bounded retries,
changing products, ambiguous quantities, hypothetical stock, reset, invalid tool
outputs, data errors, unavailable Ollama and recovery after the call limit.
The HTTP test confirms the same missing-hour guard through a cookie session.
Truncated generations are errors and never displayed as completed answers.

`ollama show qwen3:4b` and `/api/show` report thinking controls `[true]` with
default `true` for the installed model (digest `359d7dd4bcda`, Ollama 0.40.21).
Its template unconditionally opens a thinking block. Forcing `think=False`
caused reasoning to appear in content during an early validation attempt.
The agent now uses the model's declared default, removes the separate thinking
field, and sends `/no_think` as a soft request. This does not disable a
thinking-only model or guarantee speed. See [Ollama's thinking controls](https://docs.ollama.com/capabilities/thinking).

## Actual tool calculations

The six rows in the README were executed against the integrated dataset on
this PC. The croissant/10/14 output independently reproduced Alvaro's reported
batch 12, demand 15.07, leftovers 6.93 and unmet demand 0. No fixed fixture was
used for those results. Tool tests also cover 132 product/hour/stock combinations
and reproduce the synthetic dataset from its generator.

## Live Ollama checks

```powershell
.\.venv\Scripts\python.exe scripts/validate_live.py --model qwen3:4b
```

The script uses actual Ollama responses and the production HTTP application on
a temporary port. The JSON report records every request, actual model-requested
tool trace, tool result, final explanation and elapsed seconds. It compares each
executed result with a direct call to the delivered Python tool. Missing-input
clarifications remain Python-only and are not represented as model/tool calls.

The final [acceptance report](live-validation.json) passed **18/18 checks**.
It includes nine successful real model-requested forecasts, one explanation
follow-up and one actual missing-file tool error explained after a real model
request. Five missing/invalid chat input checks and the invalid JSON type check
were rejected by Python without contacting the model. The unavailable-Ollama
check made an actual connection attempt to a bound, non-listening loopback port;
the next request recovered using the real installed model in the same session.
No simulated model replies were used anywhere in this acceptance run.

| Check | Seconds | Outcome |
| --- | ---: | --- |
| Structured form, croissant/10/14 | 47.86 | Batch 12; demand 15.07; leftovers 6.93; unmet 0 |
| Explain previous leftovers | 32.78 | Uses previous tool result; no new tool call |
| Hypothetical stock 2 | 52.76 | Batch 12; demand 15.07; leftovers 2.07; unmet 3.14 |
| Return to actual stock 10 | 81.73 | New real tool call; actual stock remains 10 |
| Low stock, chat | 57.91 | Batch 12; unmet 3.14 |
| Sufficient stock, muffin/30/13 | 53.70 | Batch 0; demand 27.79; leftovers 2.21 |
| Near closing, muffin/2/17 | 38.86 | Batch 0; demand 2.86; unmet 0.86; ready at closing |
| Closed, croissant/7/18 | 25.83 | Batch 0; demand 0; leftovers 7; unmet 0 |
| Clarify the reported missing hour | 63.98 | Executes only after explicit 14:00, with stock 4 |
| Actual tool reads missing sales file | 27.53 | Visible file error; no forecast invented |
| Unavailable endpoint | 1.01 | Visible connection error; application stays running |
| Recovery in the same session | 58.01 | Successful model-requested forecast |

Successful forecasting turns in this one final run ranged from **25.83 to
81.73 seconds** (mean 53.40 s); all 18 checks took 541.96 seconds in total.
These are actual single-run observations, not a benchmark or latency guarantee.
The first earlier direct croissant/10/14 query took 16.92 seconds; it is separate
from the final run. Early attempts exposed stale forecasts influencing a return
from a hypothetical scenario and a truncated thinking response. New calculations
now receive only validated inputs; explanations retain complete tool history.
The final run above verifies both the return to actual stock and complete output.

A multi-model comparison was not made: only one model is installed here.
Alvaro's `qwen3:8b` report describes his laptop, not an independent run on this PC.

## Fifteen-minute presentation

Chrome checks on Juan's PC also verified the connected-tool/synthetic-data
notice, displayed model, health button, new-conversation reset and the exact
missing-hour sequence. After `Croissants, we have 4.` the visible response
requests the current hour and reports zero tool calls; the cards show no forecast.
Submitting the form with croissant, stock 10, 14:00 then completed a separate
real model/tool turn in **55.63 seconds**. The four cards showed 12, 15.07,
6.93 and 0, and the English model answer repeated those values. This visual
check is additional to the 18 recorded HTTP acceptance checks.

1. **0-2 min:** State the planning question and the synthetic-data limitation.
   Explain that this is a historical-average heuristic with preparation time,
   not an economic optimizer or inventory management system.
2. **2-5 min:** Use the form: croissant, stock 10, 14:00. Show the real requested
   arguments, executed tool result and the model's explanation. The four cards
   should show 12, 15.07, 6.93 and 0.
3. **5-8 min:** Ask `What if we have 2 croissants?` and explain the 3.14 unmet
   demand before the batch is available. The actual stock remains 10.
4. **8-10 min:** New conversation, then `Should we bake more?` and `Croissants,
   we have 4.` Show that the hour is requested with no tool execution. Supply
   `It is 14:00.` if time permits.
5. **10-12 min:** In a new conversation, form: muffin, stock 2, 17:00. Production
   is 0 because preparation ends at closing. Alternatively show the 18:00 case.
6. **12-15 min:** Discuss sufficient stock, tests and limitations; leave time
   for questions. Inspect the trace rather than reading a long explanation.

Before presenting, start Ollama and BakePlan, check the selected model, run one
warm-up calculation, then reset. Keep the same tested model. Allow time for
local generation and avoid submitting concurrent requests. If a call fails,
explain the visible error and retry or start a new conversation; do not present
a saved or fixture result as a live model response. Exported conversations and
the acceptance JSON are evidence from recorded runs, not replacements for the
live demonstration. Re-run acceptance checks on any other presentation laptop.
