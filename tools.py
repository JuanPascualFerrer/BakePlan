"""BakePlan planning tool: should the bakery bake another batch now, and how much?

Public function used by the agent (integration contract with agent.py):

    recommend_batch(product: str, current_stock: int, current_hour: int) -> dict

The calculation is a simple, deterministic heuristic based on historical hourly
averages from data/sales.csv and the batch settings in data/products.json.
It is not an economic optimisation and not a guarantee of real demand.
Only the Python standard library is used. The tool never changes stock or sales.
"""
import csv
import json
import math
from datetime import date
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent / "data"
SALES_FILE = DATA_DIR / "sales.csv"
PRODUCTS_FILE = DATA_DIR / "products.json"

PRODUCTS = ("croissant", "baguette", "muffin")
OPENING_HOUR = 8
CLOSING_HOUR = 18
SALES_HOURS = tuple(range(OPENING_HOUR, CLOSING_HOUR))  # 8..17; hour 8 = sales 08:00-09:00
CSV_COLUMNS = ["date", "product", "hour", "units_sold"]


class DataError(Exception):
    """A problem with data/sales.csv or data/products.json."""


# ---------------------------------------------------------------------------
# Loading and validating the data files
# ---------------------------------------------------------------------------
def _strict_int(text: str) -> int:
    """'12' -> 12. Rejects '', '1.5', 'abc' instead of guessing."""
    text = text.strip()
    if not text.lstrip("-").isdigit():
        raise ValueError(f"'{text}' is not an integer")
    return int(text)


def load_products(path: Path = PRODUCTS_FILE) -> dict:
    """Read and validate the batch settings of every product."""
    try:
        with open(path, encoding="utf-8") as f:
            config = json.load(f)
    except FileNotFoundError:
        raise DataError(f"Product settings file not found: {path.name}.")
    except json.JSONDecodeError as error:
        raise DataError(f"Product settings file {path.name} is not valid JSON ({error.msg}).")
    if not isinstance(config, dict) or not config:
        raise DataError(f"Product settings file {path.name} must contain one entry per product.")
    for name, settings in config.items():
        if not isinstance(settings, dict):
            raise DataError(f"Settings for '{name}' must be an object.")
        for key in ("batch_size", "preparation_hours"):
            value = settings.get(key)
            if type(value) is not int or value < 1:
                raise DataError(f"Invalid {key} for '{name}': it must be a positive integer.")
    return config


def load_sales(path: Path = SALES_FILE) -> list[dict]:
    """Read and validate every row of the sales history."""
    try:
        with open(path, encoding="utf-8", newline="") as f:
            reader = csv.reader(f)
            header = next(reader, None)
            if header is None:
                raise DataError(f"Sales file {path.name} is empty.")
            if [column.strip() for column in header] != CSV_COLUMNS:
                raise DataError(f"Sales file {path.name} must have the columns: {','.join(CSV_COLUMNS)}.")
            rows, seen = [], set()
            for line_number, fields in enumerate(reader, start=2):
                if not fields or all(not field.strip() for field in fields):
                    continue  # ignore blank lines
                if len(fields) != len(CSV_COLUMNS):
                    raise DataError(f"Sales file line {line_number}: expected 4 values, got {len(fields)}.")
                day, product, hour, units = (field.strip() for field in fields)
                try:
                    date.fromisoformat(day)
                    hour, units = _strict_int(hour), _strict_int(units)
                except ValueError as error:
                    raise DataError(f"Sales file line {line_number}: {error}.")
                if hour not in SALES_HOURS:
                    raise DataError(f"Sales file line {line_number}: hour {hour} is outside 8-17.")
                if units < 0:
                    raise DataError(f"Sales file line {line_number}: units_sold cannot be negative.")
                key = (day, product, hour)
                if key in seen:
                    raise DataError(f"Sales file line {line_number}: duplicate row for {product} on {day} at {hour}:00.")
                seen.add(key)
                rows.append({"date": day, "product": product, "hour": hour, "units_sold": units})
    except FileNotFoundError:
        raise DataError(f"Sales file not found: {path.name}.")
    except UnicodeDecodeError:
        raise DataError(f"Sales file {path.name} is not a valid UTF-8 text file.")
    if not rows:
        raise DataError(f"Sales file {path.name} contains no sales rows.")
    return rows


def hourly_averages(rows: list[dict], product: str) -> tuple[dict, int]:
    """Average units sold per hour for one product, and the number of days used.

    Every day of the product must have all opening hours (08-17). A missing hour
    is an error, never silently treated as zero sales.
    """
    by_day: dict[str, dict[int, int]] = {}
    for row in rows:
        if row["product"] == product:
            by_day.setdefault(row["date"], {})[row["hour"]] = row["units_sold"]
    if not by_day:
        raise DataError(f"Not enough data: the sales file has no rows for '{product}'.")
    for day, hours in sorted(by_day.items()):
        missing = [h for h in SALES_HOURS if h not in hours]
        if missing:
            raise DataError(f"Not enough data: {product} on {day} is missing hour(s) "
                            f"{', '.join(f'{h}:00' for h in missing)}.")
    days = len(by_day)
    averages = {h: sum(hours[h] for hours in by_day.values()) / days for h in SALES_HOURS}
    return averages, days


# ---------------------------------------------------------------------------
# The calculation (pure function: easy to test by hand)
# ---------------------------------------------------------------------------
def plan_batch(averages: dict, current_stock: int, current_hour: int,
               batch_size: int, preparation_hours: int) -> dict:
    """Timeline-based batch calculation.

    1. Expected demand from current_hour until closing.
    2. A batch started now is ready at current_hour + preparation_hours.
    3. Until then only the current stock can be sold; customers who find no
       product are lost (they do not wait) -> unmet demand.
    4. From the ready time until closing: projected stock + new batch.
    5. The batch covers the shortfall, rounded UP to whole batches.
    6. A batch that would be ready at or after closing is not recommended.
    """
    def demand(start: int, end: int) -> float:
        return sum(averages[h] for h in range(start, end))

    remaining = demand(current_hour, CLOSING_HOUR)
    ready_hour = current_hour + preparation_hours

    if ready_hour >= CLOSING_HOUR:
        return {
            "expected_remaining_demand": remaining, "ready_hour": ready_hour, "too_late": True,
            "demand_before_ready": remaining, "stock_at_ready": max(current_stock - remaining, 0.0),
            "unmet_before_ready": max(remaining - current_stock, 0.0), "demand_after_ready": 0.0,
            "shortfall": 0.0, "recommended_batch": 0,
            "expected_leftovers": max(current_stock - remaining, 0.0),
            "expected_unmet_demand": max(remaining - current_stock, 0.0),
        }

    before = demand(current_hour, ready_hour)
    unmet_before = max(before - current_stock, 0.0)
    stock_at_ready = max(current_stock - before, 0.0)
    after = demand(ready_hour, CLOSING_HOUR)
    shortfall = max(after - stock_at_ready, 0.0)
    # round() avoids tiny float errors such as 24.000000000004 / 12 -> 3 batches
    batches = math.ceil(round(shortfall / batch_size, 9))
    batch = batches * batch_size
    leftovers = max(stock_at_ready + batch - after, 0.0)
    unmet = unmet_before + max(after - stock_at_ready - batch, 0.0)
    return {
        "expected_remaining_demand": remaining, "ready_hour": ready_hour, "too_late": False,
        "demand_before_ready": before, "stock_at_ready": stock_at_ready,
        "unmet_before_ready": unmet_before, "demand_after_ready": after, "shortfall": shortfall,
        "recommended_batch": batch, "expected_leftovers": leftovers, "expected_unmet_demand": unmet,
    }


# ---------------------------------------------------------------------------
# Public tool
# ---------------------------------------------------------------------------
def _error(message: str) -> dict:
    return {"status": "error", "message": message}


def _num(value: float) -> float:
    """JSON-friendly float with 2 decimals (and no -0.0)."""
    return round(float(value), 2) + 0.0


def _reason(product: str, stock: int, hour: int, plan: dict, days: int, settings: dict) -> str:
    r, f = plan, lambda x: f"{_num(x):g}"  # same rounding as the returned numbers
    text = (f"Based on average hourly sales over {days} days, expected {product} demand from "
            f"{hour:02d}:00 to closing at {CLOSING_HOUR}:00 is {f(r['expected_remaining_demand'])}. ")
    if r["too_late"]:
        text += (f"A new batch needs {settings['preparation_hours']} h and would only be ready at "
                 f"{r['ready_hour']:02d}:00, at or after closing, so no batch is recommended. "
                 f"With the current stock of {stock}, expected leftovers are {f(r['expected_leftovers'])} "
                 f"and expected unmet demand is {f(r['expected_unmet_demand'])}.")
    else:
        text += (f"A batch started now would be ready at {r['ready_hour']:02d}:00. Until then expected "
                 f"demand is {f(r['demand_before_ready'])}, so stock goes from {stock} to "
                 f"{f(r['stock_at_ready'])}")
        text += (f" and {f(r['unmet_before_ready'])} expected customers cannot be served before the batch "
                 f"is ready. " if r["unmet_before_ready"] > 0 else ". ")
        text += f"Expected demand from {r['ready_hour']:02d}:00 to closing is {f(r['demand_after_ready'])}. "
        if r["recommended_batch"] == 0:
            text += "The projected stock covers it, so no new batch is needed. "
        else:
            text += (f"The shortfall of {f(r['shortfall'])} is rounded up to whole batches of "
                     f"{settings['batch_size']}: {r['recommended_batch'] // settings['batch_size']} x "
                     f"{settings['batch_size']} = {r['recommended_batch']}. ")
        text += (f"Expected leftovers at closing: {f(r['expected_leftovers'])}; "
                 f"expected unmet demand: {f(r['expected_unmet_demand'])}.")
    return text + " This is a heuristic based on historical averages, not a guarantee."


def _recommend(product, current_stock, current_hour,
               sales_path: Path = SALES_FILE, products_path: Path = PRODUCTS_FILE) -> dict:
    """Implementation of recommend_batch with configurable file paths (used by the tests)."""
    if not isinstance(product, str):
        return _error("Product must be text: croissant, baguette or muffin.")
    name = product.strip().lower()
    if name not in PRODUCTS:
        return _error(f"Unknown product '{product}'. Use exactly one of: croissant, baguette, muffin.")
    if type(current_stock) is not int:
        return _error("current_stock must be a whole number (integer), for example 10.")
    if current_stock < 0:
        return _error("current_stock cannot be negative.")
    if type(current_hour) is not int:
        return _error("current_hour must be a whole hour (integer) from 8 to 18, for example 14.")
    if not OPENING_HOUR <= current_hour <= CLOSING_HOUR:
        return _error(f"current_hour must be between {OPENING_HOUR} and {CLOSING_HOUR} "
                      f"(the shop is open 08:00-18:00).")

    if current_hour == CLOSING_HOUR:
        return {
            "status": "ok", "product": name, "current_stock": current_stock,
            "expected_remaining_demand": 0.0, "recommended_batch": 0,
            "expected_leftovers": _num(current_stock), "expected_unmet_demand": 0.0,
            "reason": "The shop is closed at 18:00, so no batch is recommended. "
                      f"The current stock of {current_stock} remains as leftovers.",
        }

    try:
        settings_all = load_products(products_path)
        if name not in settings_all:
            raise DataError(f"Product settings file has no entry for '{name}'.")
        settings = settings_all[name]
        averages, days = hourly_averages(load_sales(sales_path), name)
    except DataError as error:
        return _error(str(error))

    plan = plan_batch(averages, current_stock, current_hour,
                      settings["batch_size"], settings["preparation_hours"])
    return {
        "status": "ok",
        "product": name,
        "current_stock": current_stock,
        "expected_remaining_demand": _num(plan["expected_remaining_demand"]),
        "recommended_batch": int(plan["recommended_batch"]),
        "expected_leftovers": _num(plan["expected_leftovers"]),
        "expected_unmet_demand": _num(plan["expected_unmet_demand"]),
        "reason": _reason(name, current_stock, current_hour, plan, days, settings),
    }


def recommend_batch(product: str, current_stock: int, current_hour: int) -> dict:
    """Recommend how many units of a product to bake now so that stock lasts until closing (18:00).

    Uses average hourly sales from data/sales.csv and the batch size and
    preparation time from data/products.json. It only recommends: it never
    changes stock or records sales.

    Args:
        product: Product to plan. Exactly one of: "croissant", "baguette", "muffin".
        current_stock: Units of that product available right now (integer >= 0), given by the user.
        current_hour: Start of the current hourly interval, a whole hour from 8 to 18
            (14 means 14:00-15:00; 18 means the shop is closed).

    Returns:
        On success: {"status": "ok", "product", "current_stock", "expected_remaining_demand",
        "recommended_batch", "expected_leftovers", "expected_unmet_demand", "reason"}.
        On an expected problem: {"status": "error", "message": "..."}.
        All values are JSON-serialisable.
    """
    return _recommend(product, current_stock, current_hour)
