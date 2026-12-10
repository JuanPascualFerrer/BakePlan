# BakePlan

An AI agent for daily bakery production planning. A local Ollama model requests
`recommend_batch`; Python validates the request, executes the tool and returns
its result to the model for an English explanation. The web cards display the
tool's numbers directly.

## Integration status

Alvaro's `alvaro/tools` branch (`e582787`) is integrated, preserving his tool,
dataset, generator and tests. The production application imports `tools.py`
directly. `tools_demo.py` is a fixed integration fixture used only by automated
tests; missing real code or data never switches the application to that fixture.

The connected dataset contains **14 synthetic days**, not observations from an
operating bakery. Real tool execution means executing the Python forecasting
code on that dataset, not claiming that its input data is real customer data.
See [the tool contract, calculation and limitations](docs/tools.md).

## Run on Juan's Windows PC

The original ZIP copy at `C:\Users\jupas\Documents\BakePlan` is preserved.
The Git checkout and its separate virtual environment are here:

```powershell
cd C:\Users\jupas\Documents\BakePlan-integration
git switch juan/agent-integration
ollama list
.\.venv\Scripts\python.exe app.py --model qwen3:4b
```

Open <http://127.0.0.1:8501>. The app opens the browser unless `--no-browser`
is passed. To use the launcher instead:

```powershell
.\start.ps1 -Model qwen3:4b -Port 8501
```

If the PowerShell script cannot run under the machine's existing policy, use
the Python command above. Stop the foreground server with Ctrl+C. If the port
is occupied, use `--port 8502` and open that port.

## Install on another Windows laptop

Requires Git access to this private repository, Python 3.10+ and Ollama.
Python 3.15.0 was used for the integration checks on Juan's PC.

```powershell
git clone --branch juan/agent-integration https://github.com/JuanPascualFerrer/BakePlan.git BakePlan-integration
cd BakePlan-integration
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
ollama list
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe app.py --model qwen3:4b
```

Use a model that `ollama list` actually shows. If another laptop has `qwen3:8b`,
select it explicitly with `--model qwen3:8b`; its behavior still needs validation
on that laptop. To install the tested model when needed, explicitly run
`ollama pull qwen3:4b`. No models are downloaded or changed automatically.
Open the Ollama application; `ollama serve` is an alternative if no Ollama
service is already running. The app's **Check Ollama connection** button reports
an unavailable service or selected model and lists installed alternatives.

The same model configuration applies to web, agent and CLI:

```powershell
.\.venv\Scripts\python.exe cli.py --model qwen3:4b
# Optional shared default; explicit --model takes priority.
$env:BAKEPLAN_MODEL = 'qwen3:4b'
```

`OLLAMA_HOST` can set an alternative Ollama endpoint. The web server itself
binds only to loopback. Keep the default local endpoint for the presentation.

## Inputs and conversation

Use the planner for reliable structured inputs, or write explicit chat facts:

> It is 14:00 and we have 10 croissants left. Should we bake another batch?

Python maintains validated inputs independently of model messages. Stock 10
does not imply hour 10. Missing inputs cause a clarification **before any model
or tool execution**. Model arguments that disagree with validated inputs are
rejected and returned to the model for correction, within three tool requests
and four model rounds. The trace distinguishes executed and rejected requests.
New recommendations require an actual model-requested tool execution.
New calculations receive the validated inputs without earlier forecasts from
other scenarios. Explanations still receive complete conversation/tool history.

Supported products are croissant, baguette and muffin; chat plurals are mapped
to singular identifiers. Stock must be a non-negative integer. Whole hours
08:00 through 18:00 are supported; 14:30 is not silently rounded. Structured
JSON and tool requests reject booleans, decimal values and quoted numbers.

Chat parsing is deliberately conservative and uses explicit English patterns
such as `we have 4`, `stock 4`, `4 croissants left`, `at 14`, `hour 14` and `14:00`.
Unrecognized numbers, alternative quantities, or multiple products require
clarification. A bare integer is accepted only when replying to one specifically
requested numeric field. Replacing the product requires its own stock.
Use the form when wording is not recognized. This is not a general natural
language parser; pronouns, negation, complex conditions and inventory
transactions are not supported.

`Why?` explains the previous calculation. `What if we have 2 croissants?`
creates a separate hypothetical scenario; `Back to actual stock. Should we bake
more?` returns to the confirmed stock. Recommendations never bake products,
record sales or update inventory. **New conversation** (CLI `/reset`) clears
both validated inputs and the last six completed conversation turns.

## Reproducible tool results

These are outputs of the integrated tool on the delivered synthetic dataset:

| Product | Stock | Hour | Units to bake | Remaining demand | Leftovers | Unmet demand |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| croissant | 10 | 14 | 12 | 15.07 | 6.93 | 0.00 |
| croissant | 2 | 14 | 12 | 15.07 | 2.07 | 3.14 |
| baguette | 8 | 11 | 48 | 53.21 | 2.79 | 0.00 |
| muffin | 30 | 13 | 0 | 27.79 | 2.21 | 0.00 |
| muffin | 2 | 17 | 0 | 2.86 | 0.00 | 0.86 |
| croissant | 7 | 18 | 0 | 0.00 | 7.00 | 0.00 |

For example, reproduce the first result without Ollama:

```powershell
.\.venv\Scripts\python.exe -c "from tools import recommend_batch; print(recommend_batch('croissant', 10, 14))"
```

At 18:00 the shop is closed. No new batch or remaining demand is reported;
existing stock becomes leftovers. Batches finishing at or after closing are
not recommended. Sales lost while a batch is being prepared stay unmet even
when more products become available later. Missing historical hours are errors,
not zero sales. Calculations use internal precision and round final figures to
two decimals; see `reason` for availability time and the calculation timeline.

## Verification

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m pip check
# Opt-in acceptance checks: requires a running Ollama and the selected model.
.\.venv\Scripts\python.exe scripts/validate_live.py --model qwen3:4b
```

Automatic tests run without Ollama and use simulated model replies for agent
and HTTP orchestration. The tool tests execute actual Python calculations using
temporary hand-checked fixtures and the delivered dataset. They cover low and
sufficient stock, closing, invalid types, missing/malformed files, missing
historical hours and all product/hour combinations. Agent/HTTP checks cover the
reported missing-hour sequence, contradictory model arguments, hypothetical
stock, resets, unavailable Ollama, missing models, request limits and recovery.

The opt-in live script starts its own temporary local HTTP server and sends
requests through the application with **real Ollama responses**, saving actual
arguments, tool results, explanations and elapsed time to
[the live acceptance report](docs/live-validation.json). Python-only
clarifications are identified by an empty tool trace. See
[the validation notes and presentation runbook](docs/validation.md) for measured
results, test counts and the distinction between simulated and live checks.

## Boundaries

Forecasting is a historical-average heuristic, not economic optimization or a
guarantee. Fourteen synthetic days do not model weekday, weather, holiday or
stockout-censored demand effects. Expected decimal demand is an average, not
fractional physical stock. The model's prose can vary and remains fallible;
inspect the tool result and cards for authoritative quantities. Marked reasoning
is removed from the display. Ollama's declared model thinking default is used
so thinking-only models keep reasoning in a separate, undisplayed field.
The `/no_think` soft switch is also sent, but does not guarantee low latency
on every model or laptop. Truncated generations are reported as errors.
Failed/incomplete turns are not stored as
completed tool protocol, and the application remains available for another
request or reset. This standard-library web server is for a local university
demo, not an Internet deployment.
