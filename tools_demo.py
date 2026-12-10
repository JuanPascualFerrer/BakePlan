"""Fixed integration fixture. This is NOT Alvaro's forecasting implementation."""


def recommend_batch(product: str, current_stock: int, current_hour: int) -> dict:
    """Return a fixed fixture for one integration test, not a real forecast.

    Args:
        product: Product identifier, such as croissant.
        current_stock: Units currently available.
        current_hour: Start of the current hourly interval.
    """
    if (product, current_stock, current_hour) != ("croissant", 10, 14):
        return {
            "status": "error",
            "message": (
                "Only a fixed integration fixture is available. Test with "
                "croissant, stock 10, hour 14. Real forecasts require Alvaro's "
                "tools.py and data files."
            ),
        }
    return {
        "status": "ok",
        "product": "croissant",
        "current_stock": 10,
        "expected_remaining_demand": 40.0,
        "recommended_batch": 36,
        "expected_leftovers": 6.0,
        "expected_unmet_demand": 0.0,
        "reason": (
            "Fixed integration fixture, NOT a forecast from sales data. "
            "Assumed demand is 8 before the batch is ready at 15:00 and 32 "
            "afterwards. Stock at 15:00 is 2. A batch of 36 leaves 6 units."
        ),
    }
