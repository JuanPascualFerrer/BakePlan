# BakePlan planning tool: data, algorithm and limitations

Author of this part: Álvaro Ibor. Files: `tools.py`, `data/sales.csv`, `data/products.json`,
`data/generate_sales.py`, `tests/test_tools.py`.

## How to run

Only the Python standard library is needed for the tool and the tests (no Ollama, no extra packages).

```powershell
python -m unittest discover -s tests -v      # 27 tests
python data/generate_sales.py                # regenerates data/sales.csv (always identical)
python -c "from tools import recommend_batch; print(recommend_batch('croissant', 10, 14))"
```

On Windows, `py` can be used instead of `python`. Paths are resolved from the location of `tools.py`,
so the commands work from any folder.

## Integration contract (used by `agent.py`)

```python
from tools import recommend_batch

recommend_batch(product: str, current_stock: int, current_hour: int) -> dict
```

| Argument | Meaning |
|---|---|
| `product` | `"croissant"`, `"baguette"` or `"muffin"`. Case and surrounding spaces are ignored; plurals are rejected. |
| `current_stock` | Units available now, given by the user. Integer ≥ 0 (`bool`, `float` and text are rejected). |
| `current_hour` | Start of the current hourly interval, integer 8–18. `14` means 14:00–15:00. `18` means the shop is closed. |

Success: `status, product, current_stock, expected_remaining_demand, recommended_batch,
expected_leftovers, expected_unmet_demand, reason`. Expected problems: `{"status": "error", "message": ...}`.
All values are plain JSON types (floats rounded to 2 decimals, `recommended_batch` is an `int`).
The tool only recommends: it never changes stock or records sales.

## Data (synthetic)

**The sales data is synthetic.** It was generated for this prototype by `data/generate_sales.py`
(fixed seed 2026) and does not come from a real bakery.

* `data/sales.csv`: columns `date,product,hour,units_sold`. 14 days (2026-11-26 to 2026-12-09) ×
  3 products × 10 opening hours = 420 rows. Rows with zero sales are included. The row for hour 8 is the
  sales between 08:00 and 09:00; the last row of a day is hour 17 (17:00–18:00).
* Patterns: croissants sell mostly in the morning, baguettes peak around midday and muffins sell more in
  the afternoon. Each day has a random day factor (busier or quieter) and each hour has random
  (Poisson) variation.
* Average units per hour in the delivered file:

| Hour | 08 | 09 | 10 | 11 | 12 | 13 | 14 | 15 | 16 | 17 | Day |
|---|---|---|---|---|---|---|---|---|---|---|---|
| croissant | 15.07 | 14.50 | 11.43 | 6.93 | 6.29 | 4.93 | 5.14 | 4.00 | 3.43 | 2.50 | 74.21 |
| baguette | 3.43 | 4.50 | 6.14 | 7.71 | 12.71 | 10.00 | 6.64 | 5.29 | 5.93 | 4.93 | 67.29 |
| muffin | 1.86 | 2.64 | 3.07 | 3.50 | 4.14 | 5.07 | 6.21 | 7.64 | 6.00 | 2.86 | 43.00 |

* `data/products.json`: batch size and preparation time per product. These are **assumptions of the
  prototype**, not real bakery data: croissant 12 per batch, baguette 6, muffin 6, all with 1 hour of
  preparation.

## Algorithm

1. Compute the historical **average sales of each hour** for the product (all 14 days, no weekday filter).
2. `expected_remaining_demand` = sum of the averages from `current_hour` until closing (18:00).
3. A batch started now is ready at `current_hour + preparation_hours`.
4. Until then, only the current stock can be sold. Demand above the stock in that period is **unmet**:
   customers are assumed not to wait.
5. Projected stock at the ready time = `max(stock − demand before ready, 0)`.
6. Expected demand from the ready time until closing.
7. `recommended_batch` = shortfall (step 6 − step 5), **rounded up to a whole number of batches**.
   It is 0 when the projected stock is enough. It is never negative.
8. Leftovers and unmet demand follow from that timeline. This identity always holds:
   `remaining demand = (stock + batch − leftovers) + unmet demand`.
9. If the batch would be ready at or after closing, the recommendation is 0. At 18:00 the shop is closed:
   the recommendation is 0 and the current stock is reported as leftovers.

`reason` is a fixed English template filled with the calculated numbers. It is not produced by a language
model.

### Worked example (checked by hand)

Croissant, 14:00, stock 10, batch 12, 1 h preparation. Demand in 14:00–15:00 is 5.14, so the stock falls
to 4.86. Demand from 15:00 to 18:00 is 4.00 + 3.43 + 2.50 = 9.93. The shortfall is 9.93 − 4.86 = 5.07,
which rounds up to one batch of 12. Leftovers are 4.86 + 12 − 9.93 = 6.93. Unmet demand is 0.
Remaining demand is 5.14 + 9.93 = 15.07.

## Robustness: validated situations

Unknown or plural product, non-text product. Negative stock, or stock that is text, decimal or boolean.
Hour outside 8–18 or not an integer. The following data problems are also detected:

* sales file missing, empty, without rows, or with the wrong columns
* a row with the wrong number of values, a non-integer hour or quantity, an invalid date, an hour
  outside 8–17, negative sales or a duplicate row
* **a day that is missing an hour**: this is an error and is never treated as zero sales
* a product without sales data
* a missing or invalid JSON settings file, a product missing from it, or a `batch_size` or
  `preparation_hours` that is not a positive integer

Each of these returns `status: "error"` with a clear message. Numbers are never invented.

## Assumptions and limitations

* This is a **heuristic based on averages**. It is not an economic optimisation (it ignores prices, costs
  and the value of a lost sale) and it does not guarantee real demand.
* Rounding up to whole batches means it usually prefers a few leftovers to running out after the batch
  is ready.
* **Censored demand:** past sales can underestimate real demand on days when a product sold out, because
  the customers who found nothing are not in the data.
* There is no weekday, weather or holiday effect, and no adjustment for whether today is busier than
  usual. The data covers only 14 synthetic days.
* Only whole hours are used. Demand is assumed to be spread evenly within each hour.
* Customers who arrive while the batch is in the oven are assumed to leave (unmet demand).

## Demo queries: real results

Alvaro reported the tool outputs below and a live `qwen3:8b` run of the same three questions
on his laptop (10 December 2026). During integration on Juan's PC, all three numeric tool outputs
were independently reproduced by calling `recommend_batch` with the delivered dataset.
Only `qwen3:4b` is installed on Juan's PC; the `qwen3:8b` model run was not independently repeated here.
See [integration validation](validation.md) and [the recorded live run](live-validation.json)
for the model, arguments, responses and timings actually measured on Juan's PC.
The wording of the agent's answers can vary between runs; the tool's numbers do not.

**1. "It is 14:00 and we have 10 croissants left. Should we bake another batch?"**
`recommend_batch("croissant", 10, 14)`
```json
{"status": "ok", "product": "croissant", "current_stock": 10, "expected_remaining_demand": 15.07,
 "recommended_batch": 12, "expected_leftovers": 6.93, "expected_unmet_demand": 0.0,
 "reason": "Based on average hourly sales over 14 days, expected croissant demand from 14:00 to closing at 18:00 is 15.07. A batch started now would be ready at 15:00. Until then expected demand is 5.14, so stock goes from 10 to 4.86. Expected demand from 15:00 to closing is 9.93. The shortfall of 5.07 is rounded up to whole batches of 12: 1 x 12 = 12. Expected leftovers at closing: 6.93; expected unmet demand: 0. This is a heuristic based on historical averages, not a guarantee."}
```

**2. "It is 11:00 and we only have 8 baguettes left. How many should we bake?"**
`recommend_batch("baguette", 8, 11)` → batch **48** (8 × 6) before the lunch peak. Remaining demand 53.21,
leftovers 2.79, unmet 0.0.
```json
{"status": "ok", "product": "baguette", "current_stock": 8, "expected_remaining_demand": 53.21,
 "recommended_batch": 48, "expected_leftovers": 2.79, "expected_unmet_demand": 0.0,
 "reason": "Based on average hourly sales over 14 days, expected baguette demand from 11:00 to closing at 18:00 is 53.21. A batch started now would be ready at 12:00. Until then expected demand is 7.71, so stock goes from 8 to 0.29. Expected demand from 12:00 to closing is 45.5. The shortfall of 45.21 is rounded up to whole batches of 6: 8 x 6 = 48. Expected leftovers at closing: 2.79; expected unmet demand: 0. This is a heuristic based on historical averages, not a guarantee."}
```

**3. "It is 13:00 and we still have 30 muffins. Do we need another batch?"**
`recommend_batch("muffin", 30, 13)` → **no batch**. Remaining demand 27.79, leftovers 2.21, unmet 0.0.
```json
{"status": "ok", "product": "muffin", "current_stock": 30, "expected_remaining_demand": 27.79,
 "recommended_batch": 0, "expected_leftovers": 2.21, "expected_unmet_demand": 0.0,
 "reason": "Based on average hourly sales over 14 days, expected muffin demand from 13:00 to closing at 18:00 is 27.79. A batch started now would be ready at 14:00. Until then expected demand is 5.07, so stock goes from 30 to 24.93. Expected demand from 14:00 to closing is 22.71. The projected stock covers it, so no new batch is needed. Expected leftovers at closing: 2.21; expected unmet demand: 0. This is a heuristic based on historical averages, not a guarantee."}
```

Optional extra (too late to bake), also executed: `recommend_batch("muffin", 2, 17)` → batch 0, because
the batch would only be ready at 18:00. Leftovers 0.0, unmet 0.86.

## Dependencies

None beyond the Python standard library (`csv`, `json`, `math`, `pathlib`, `datetime`, `unittest`).
