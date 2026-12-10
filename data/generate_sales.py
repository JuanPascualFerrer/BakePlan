"""Generate the SYNTHETIC hourly sales dataset data/sales.csv.

The data is invented for the prototype; it does not come from a real bakery.
It is reproducible: the same seed always produces exactly the same file.

    python data/generate_sales.py

Patterns (expected units per hour, before random variation):
  * croissant: strongest in the morning (breakfast)
  * baguette:  peak around midday (lunch)
  * muffin:    some demand in the afternoon (coffee break / after school)
Each day gets a random day factor (busier or quieter day) and each hour gets
Poisson noise, so the 14 days are similar but not identical.
"""
import csv
import math
import random
from datetime import date, timedelta
from pathlib import Path

SEED = 2026
FIRST_DAY = date(2026, 11, 26)   # 14 days: 2026-11-26 .. 2026-12-09
DAYS = 14
HOURS = range(8, 18)             # row "8" = sales between 08:00 and 09:00; last row 17:00-18:00
OUTPUT = Path(__file__).resolve().parent / "sales.csv"

# Expected units sold per hour, for hours 08..17
PATTERNS = {
    "croissant": [14, 16, 12, 8, 6, 5, 4, 4, 3, 2],
    "baguette": [3, 4, 6, 9, 12, 11, 7, 5, 6, 5],
    "muffin": [2, 2, 3, 3, 4, 5, 7, 8, 7, 4],
}


def poisson(rng: random.Random, mean: float) -> int:
    """Poisson random number (Knuth's algorithm, fine for small means)."""
    limit, k, p = math.exp(-mean), 0, 1.0
    while True:
        p *= rng.random()
        if p <= limit:
            return k
        k += 1


def generate() -> list[list]:
    rng = random.Random(SEED)
    rows = []
    for d in range(DAYS):
        day = (FIRST_DAY + timedelta(days=d)).isoformat()
        for product, pattern in PATTERNS.items():
            day_factor = max(0.6, rng.gauss(1.0, 0.12))
            for hour, mean in zip(HOURS, pattern):
                rows.append([day, product, hour, poisson(rng, mean * day_factor)])
    return rows


def main() -> None:
    with OUTPUT.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["date", "product", "hour", "units_sold"])
        writer.writerows(generate())
    print(f"Wrote {OUTPUT}")


if __name__ == "__main__":
    main()
