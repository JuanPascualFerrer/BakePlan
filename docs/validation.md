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

The final acceptance report and measured timing summary are recorded after
the full live run completes. The first direct live croissant/10/14 query succeeded
in 16.92 seconds. Response times vary with the conversation and machine load;
this is not a benchmark or a guarantee. A multi-model comparison was not made:
only one model is installed here. Alvaro's `qwen3:8b` report describes his laptop,
not an independent run on this PC.

## Fifteen-minute presentation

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
