"""Tests for tools.py (no Ollama needed).

    python -m unittest discover -s tests -v

Most tests use a small hand-made dataset written to a temporary folder, so every
expected number below can be checked with pen and paper:

  croissant (batch 12, preparation 1 h), average units per hour:
      08:10  09:10  10:8  11:6  12:4  13:4  14:4  15:4  16:2  17:2
      (day 1 = average + 1, day 2 = average - 1)
  baguette  (batch 6, preparation 2 h): average 3 every hour (day 1 = 2, day 2 = 4)
  muffin    has settings but NO sales rows (insufficient data)
"""
import csv
import json
import math
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import tools  # noqa: E402
from tools import _recommend, recommend_batch  # noqa: E402

CROISSANT_AVG = [10, 10, 8, 6, 4, 4, 4, 4, 2, 2]
OK_KEYS = {"status", "product", "current_stock", "expected_remaining_demand", "recommended_batch",
           "expected_leftovers", "expected_unmet_demand", "reason"}


def fixture_rows():
    rows = []
    for day, delta in (("2026-12-01", 1), ("2026-12-02", -1)):
        for hour, avg in zip(range(8, 18), CROISSANT_AVG):
            rows.append([day, "croissant", hour, avg + delta])
        for hour in range(8, 18):
            rows.append([day, "baguette", hour, 3 - delta])
    return rows


FIXTURE_PRODUCTS = {
    "croissant": {"batch_size": 12, "preparation_hours": 1},
    "baguette": {"batch_size": 6, "preparation_hours": 2},
    "muffin": {"batch_size": 6, "preparation_hours": 1},
}


class FixtureCase(unittest.TestCase):
    """Writes the hand-made dataset to a temporary folder for each test."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.sales = self.dir / "sales.csv"
        self.products = self.dir / "products.json"
        self.write_sales(fixture_rows())
        self.write_products(FIXTURE_PRODUCTS)

    def tearDown(self):
        self.tmp.cleanup()

    def write_sales(self, rows, header=("date", "product", "hour", "units_sold")):
        with self.sales.open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f, lineterminator="\n")
            if header is not None:
                writer.writerow(header)
            writer.writerows(rows)

    def write_products(self, config):
        self.products.write_text(json.dumps(config), encoding="utf-8")

    def run_tool(self, product, stock, hour):
        return _recommend(product, stock, hour, self.sales, self.products)

    def assertOk(self, result, remaining, batch, leftovers, unmet):
        self.assertEqual(result["status"], "ok", result)
        self.assertEqual(set(result), OK_KEYS)
        self.assertAlmostEqual(result["expected_remaining_demand"], remaining, places=2)
        self.assertEqual(result["recommended_batch"], batch)
        self.assertAlmostEqual(result["expected_leftovers"], leftovers, places=2)
        self.assertAlmostEqual(result["expected_unmet_demand"], unmet, places=2)
        json.dumps(result, allow_nan=False)  # must be JSON-serialisable

    def assertError(self, result, *words):
        self.assertEqual(result["status"], "error", result)
        self.assertEqual(set(result), {"status", "message"})
        for word in words:
            self.assertIn(word.lower(), result["message"].lower())


class TestRecommendation(FixtureCase):
    def test_low_stock_recommends_a_batch(self):
        # 14:00, stock 2. Remaining 4+4+2+2 = 12. Ready 15:00. Before: 4 -> 2 unmet, stock 0.
        # After: 4+2+2 = 8 -> 1 batch of 12 -> leftovers 4.
        r = self.run_tool("croissant", 2, 14)
        self.assertOk(r, remaining=12, batch=12, leftovers=4, unmet=2)
        self.assertIn("15:00", r["reason"])

    def test_enough_stock_recommends_zero(self):
        # 14:00, stock 20. Before 4 -> 16 left. After 8 -> no batch, leftovers 8.
        self.assertOk(self.run_tool("croissant", 20, 14), remaining=12, batch=0, leftovers=8, unmet=0)

    def test_rounds_up_to_batch_multiple(self):
        # 12:00, stock 5. Remaining 20. Before 4 -> 1 left. After 16 -> shortfall 15 -> 2 x 12 = 24.
        # Leftovers 1 + 24 - 16 = 9.
        self.assertOk(self.run_tool("croissant", 5, 12), remaining=20, batch=24, leftovers=9, unmet=0)

    def test_exact_multiple_is_not_rounded_further(self):
        # baguette, 2 h preparation. 10:00, stock 6. Remaining 8 x 3 = 24. Ready 12:00.
        # Before 6 -> 0 left. After 6 x 3 = 18 -> exactly 3 x 6 = 18, leftovers 0.
        self.assertOk(self.run_tool("baguette", 6, 10), remaining=24, batch=18, leftovers=0, unmet=0)

    def test_shortage_during_preparation_counts_as_unmet(self):
        # baguette, 10:00, stock 2. Before ready (10-12): 6 -> 4 customers lost, they do not wait.
        # After: 18 -> 3 batches of 6 = 18. Leftovers 0, unmet 4.
        self.assertOk(self.run_tool("baguette", 2, 10), remaining=24, batch=18, leftovers=0, unmet=4)

    def test_preparation_ending_at_closing_recommends_zero(self):
        # baguette, 16:00 + 2 h = 18:00 = closing. Remaining 6, stock 2 -> unmet 4.
        r = self.run_tool("baguette", 2, 16)
        self.assertOk(r, remaining=6, batch=0, leftovers=0, unmet=4)
        self.assertIn("closing", r["reason"])
        # croissant, 17:00 + 1 h = 18:00. Remaining 2, stock 5 -> leftovers 3.
        self.assertOk(self.run_tool("croissant", 5, 17), remaining=2, batch=0, leftovers=3, unmet=0)

    def test_preparation_ending_after_closing_recommends_zero(self):
        # baguette, 17:00 + 2 h = 19:00. Remaining 3, stock 1 -> unmet 2.
        self.assertOk(self.run_tool("baguette", 1, 17), remaining=3, batch=0, leftovers=0, unmet=2)

    def test_shop_closed_at_18(self):
        r = self.run_tool("croissant", 7, 18)
        self.assertOk(r, remaining=0, batch=0, leftovers=7, unmet=0)
        self.assertIn("closed", r["reason"])

    def test_zero_stock_at_opening(self):
        # 08:00, stock 0. Remaining 54. Before (08) 10 -> 10 unmet. After 44 -> 4 x 12 = 48 -> leftovers 4.
        self.assertOk(self.run_tool("croissant", 0, 8), remaining=54, batch=48, leftovers=4, unmet=10)

    def test_product_name_is_normalised(self):
        self.assertEqual(self.run_tool(" Croissant ", 2, 14)["product"], "croissant")

    def test_types_of_success_values(self):
        r = self.run_tool("croissant", 2, 14)
        self.assertIsInstance(r["recommended_batch"], int)
        self.assertIsInstance(r["current_stock"], int)
        for key in ("expected_remaining_demand", "expected_leftovers", "expected_unmet_demand"):
            self.assertIsInstance(r[key], float)
        self.assertIsInstance(r["reason"], str)


class TestInvalidInputs(FixtureCase):
    def test_unknown_or_plural_product(self):
        self.assertError(self.run_tool("bread", 5, 10), "unknown product")
        self.assertError(self.run_tool("croissants", 5, 10), "unknown product")
        self.assertError(self.run_tool("", 5, 10), "unknown product")
        self.assertError(self.run_tool(5, 5, 10), "product")
        self.assertError(self.run_tool(None, 5, 10), "product")

    def test_invalid_stock(self):
        self.assertError(self.run_tool("croissant", -1, 10), "negative")
        for bad in ("10", 3.5, True, None):
            self.assertError(self.run_tool("croissant", bad, 10), "current_stock")

    def test_invalid_hour(self):
        for bad in (7, 19, -1, 0):
            self.assertError(self.run_tool("croissant", 5, bad), "current_hour")
        for bad in ("14", 14.0, 14.5, False, None):
            self.assertError(self.run_tool("croissant", 5, bad), "current_hour")


class TestInvalidData(FixtureCase):
    def test_missing_sales_file(self):
        self.sales.unlink()
        self.assertError(self.run_tool("croissant", 5, 10), "not found")

    def test_empty_sales_file(self):
        self.sales.write_text("", encoding="utf-8")
        self.assertError(self.run_tool("croissant", 5, 10), "empty")

    def test_header_without_rows(self):
        self.write_sales([])
        self.assertError(self.run_tool("croissant", 5, 10), "no sales rows")

    def test_wrong_header(self):
        self.write_sales(fixture_rows(), header=("day", "product", "hour", "sold"))
        self.assertError(self.run_tool("croissant", 5, 10), "columns")

    def test_malformed_rows(self):
        cases = [
            (["2026-12-03", "croissant", 8], "expected 4 values"),
            (["2026-12-03", "croissant", "abc", 5], "not an integer"),
            (["2026-12-03", "croissant", 8, "1.5"], "not an integer"),
            (["2026-12-03", "croissant", 8, ""], "not an integer"),
            (["2026-12-03", "croissant", 20, 5], "outside 8-17"),
            (["2026-12-03", "croissant", 8, -2], "negative"),
            (["03/12/2026", "croissant", 8, 5], "line"),
            (["2026-12-01", "croissant", 8, 5], "duplicate"),
        ]
        for bad_row, words in cases:
            with self.subTest(row=bad_row):
                self.write_sales(fixture_rows() + [bad_row])
                self.assertError(self.run_tool("croissant", 5, 10), words)

    def test_missing_hour_is_not_treated_as_zero(self):
        rows = [r for r in fixture_rows() if not (r[0] == "2026-12-02" and r[1] == "croissant" and r[2] == 13)]
        self.write_sales(rows)
        self.assertError(self.run_tool("croissant", 5, 10), "missing hour", "13:00")

    def test_product_without_sales_data(self):
        self.assertError(self.run_tool("muffin", 5, 10), "not enough data")

    def test_invalid_product_settings(self):
        cases = [
            ({**FIXTURE_PRODUCTS, "croissant": {"batch_size": 0, "preparation_hours": 1}}, "batch_size"),
            ({**FIXTURE_PRODUCTS, "croissant": {"batch_size": 12, "preparation_hours": "1"}}, "preparation_hours"),
            ({**FIXTURE_PRODUCTS, "croissant": {"batch_size": 12}}, "preparation_hours"),
            ({**FIXTURE_PRODUCTS, "croissant": {"batch_size": 1.5, "preparation_hours": 1}}, "batch_size"),
            ({"baguette": FIXTURE_PRODUCTS["baguette"]}, "no entry for 'croissant'"),
            ([], "one entry per product"),
        ]
        for config, words in cases:
            with self.subTest(config=config):
                self.write_products(config)
                self.assertError(self.run_tool("croissant", 5, 10), words)

    def test_missing_or_broken_settings_file(self):
        self.products.write_text("{not json", encoding="utf-8")
        self.assertError(self.run_tool("croissant", 5, 10), "not valid json")
        self.products.unlink()
        self.assertError(self.run_tool("croissant", 5, 10), "not found")


class TestRealDataset(unittest.TestCase):
    """The delivered data/sales.csv and data/products.json."""

    def test_dataset_shape(self):
        with tools.SALES_FILE.open(encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(list(rows[0]), ["date", "product", "hour", "units_sold"])
        self.assertEqual(len({r["date"] for r in rows}), 14)
        self.assertEqual(len(rows), 14 * 3 * 10)  # every day, product and opening hour

    def test_dataset_is_reproducible(self):
        sys.path.insert(0, str(ROOT / "data"))
        import generate_sales
        with tools.SALES_FILE.open(encoding="utf-8", newline="") as f:
            saved = [[r[0], r[1], int(r[2]), int(r[3])] for r in list(csv.reader(f))[1:]]
        self.assertEqual(saved, generate_sales.generate())

    def test_every_product_and_hour_is_consistent(self):
        settings = json.loads(tools.PRODUCTS_FILE.read_text(encoding="utf-8"))
        for product in ("croissant", "baguette", "muffin"):
            for hour in range(8, 19):
                for stock in (0, 5, 20, 80):
                    with self.subTest(product=product, hour=hour, stock=stock):
                        r = recommend_batch(product, stock, hour)
                        self.assertEqual(r["status"], "ok", r)
                        self.assertEqual(set(r), OK_KEYS)
                        batch = r["recommended_batch"]
                        self.assertGreaterEqual(batch, 0)
                        self.assertEqual(batch % settings[product]["batch_size"], 0)
                        # every expected customer is either served or unmet:
                        # remaining = (stock + batch - leftovers) + unmet
                        served = stock + batch - r["expected_leftovers"]
                        self.assertTrue(math.isclose(served + r["expected_unmet_demand"],
                                                     r["expected_remaining_demand"], abs_tol=0.02), r)
                        if hour + settings[product]["preparation_hours"] >= 18:
                            self.assertEqual(batch, 0)

    def test_works_from_another_working_directory(self):
        old = os.getcwd()
        with tempfile.TemporaryDirectory() as other:
            os.chdir(other)
            try:
                self.assertEqual(recommend_batch("croissant", 10, 14)["status"], "ok")
            finally:
                os.chdir(old)


if __name__ == "__main__":
    unittest.main()
