# BakePlan

An AI agent for daily bakery production planning.

**Juan Pascual Ferrer and Álvaro Ibor** · Final project · Demo: 11 December 2026.

BakePlan uses a local Ollama model to request a Python planning tool and explain whether to bake another batch, balancing remaining demand, leftovers and unmet demand.

## Current status

Juan's agent, terminal interface and web interface are implemented. The repository currently uses a **fixed integration fixture**, clearly labelled in both interfaces. It is **not yet a sales-based forecasting application**: Alvaro must add tools.py and the data folder before the final presentation. Merely opening the CLI is not a live tool-calling test; run the example query below and inspect the trace.

## Start on another Windows laptop

Install Git, Python 3.10+ and [Ollama](https://ollama.com/download/windows). Agent/server checks passed with Python 3.15.0 and Ollama Python SDK 0.6.5.

Open PowerShell in a folder where you want the project:

```powershell
git clone https://github.com/JuanPascualFerrer/BakePlan.git
cd BakePlan
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
ollama pull qwen3:4b
.\.venv\Scripts\python.exe app.py
```

Sign in to GitHub if Git requests it; this repository is private. The app opens at http://127.0.0.1:8501. Keep the terminal open. Ctrl+C stops it. Ollama must be running. Download the model on the laptop too: models and .venv are intentionally excluded from Git. Initial setup requires internet; ordinary planning uses the local model and local files.

After setup, start.ps1 is an optional shortcut. If execution policy blocks it, use the direct Python command above; no policy changes are necessary.

CLI alternative: `.\.venv\Scripts\python.exe cli.py`.

## Interface

- Product, stock and hour form, plus free-text conversation.
- Six recent complete conversation turns retained in agent memory.
- Cards populated from tool results, not parsed from model prose.
- Actual function names, arguments and JSON results in Tool execution.
- Explicit integration-demo banner while the real tool is absent.
- Connection check, conversation reset and JSON conversation export.
- Per-browser sessions, safe text rendering, invalid-input checks and bounded calls.

The server binds only to 127.0.0.1. It is a local class prototype, not a public production server. The visible transcript is temporary. Refreshing clears the visible transcript; use New conversation to clear retained agent context too. Sessions expire after an hour of inactivity.

## First live test

> It is 14:00 and we have 10 croissants left. Should we bake another batch?

Look for recommend_batch with product=croissant, current_stock=10, current_hour=14. The fixture returns batch 36, remaining demand 40, leftovers 6, unmet demand 0. These are fixed test values, not results from a sales dataset. Other inputs return an explicit fixture limitation until the real planning tool is installed.

Follow-up: "Why are there 6 leftovers?" Reset, then ask "Should we bake more?" to test missing-information handling. Keep the Tool execution panel open in the demo.

## Integration with Alvaro

Put his tools.py alongside agent.py and his data folder at the project root. Restart the Python app. It automatically imports the real tool instead of the fixture. A broken real import is visible; it never silently switches to demo data.

```python
recommend_batch(product: str, current_stock: int, current_hour: int) -> dict
```

Success keys: status=ok, product, current_stock, expected_remaining_demand, recommended_batch, expected_leftovers, expected_unmet_demand, reason. Expected errors: {"status": "error", "message": "..."}. All values must be JSON serializable and finite.

Products: croissant, baguette, muffin. Stock: nonnegative integer. Hours: integer 8 through 18; hour 18 means the bakery is closed. Data and preparation/batch configuration belong to Alvaro's tool.

Ownership: Juan edits agent.py, prompts.py, cli.py, app.py and index.html. Alvaro edits tools.py, data/ and forecasting tests. Coordinate changes to the shared signature and README. Use separate branches and pull before editing:

```powershell
git pull --ff-only
git switch -c juan/interface-improvements
```

## Model and implementation

Default: qwen3:4b. To try another already-downloaded model supporting tool calls:

```powershell
.\.venv\Scripts\python.exe app.py --model qwen3:8b
```

Compare identical queries on the same laptop: correct calls, faithful figures, clarification of missing inputs, response time. No model benchmark has been run yet.

The agent passes tool schemas to Ollama; the model requests a call; Python checks the name and arguments, executes the allowlisted function and returns a role=tool message. The model then explains it. There are at most three tool calls and four model rounds per question. Failed/incomplete turns are not retained in memory.

think=False and /no_think request shorter responses. Some model builds can still emit marked reasoning in content: the display strips marked sections, including the observed prefix ending with </think>. This does not guarantee reduced generation time. The separate thinking field is never displayed.

## Checks and presentation readiness

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Eleven automated agent/server checks passed locally. Agent tests use simulated model responses. Web-server checks run locally without Ollama. These do not prove live tool calling or prediction quality; live verification on the presentation laptop remains required.

Before presenting:
1. Add and test the real planning tool and synthetic sales data.
2. Run the exact integration query and inspect the actual tool trace.
3. Test low stock, sufficient stock, near closing and invalid input.
4. Rehearse on the laptop, plugged in, with Ollama and the model already loaded.
5. Explain the simple forecast and its limitations honestly.

Sources: [Ollama tool calling](https://docs.ollama.com/capabilities/tool-calling), [Python SDK](https://github.com/ollama/ollama-python), [Qwen3](https://qwenlm.github.io/blog/qwen3/).
