"""Conservative user-input parsing, independent of model messages and tool output."""

import re

PRODUCTS = ("croissant", "baguette", "muffin")
FIELDS = ("product", "current_stock", "current_hour")
NUMBER = r'''(?:["'][^"']*["']|[+-]?\d+(?:\.\d+)?|true|false)'''
PRODUCT_WORD = r"(?:croissants?|baguettes?|muffins?)"


def validate_values(values):
    """Validate structured user facts without coercing JSON types."""
    errors = {}
    if "product" in values:
        value = values["product"]
        if not isinstance(value, str) or value.strip().lower() not in PRODUCTS:
            errors["product"] = "Choose one product: croissant, baguette or muffin."
    if "current_stock" in values:
        value = values["current_stock"]
        if type(value) is not int or value < 0:
            errors["current_stock"] = "Stock must be a non-negative integer."
    if "current_hour" in values:
        value = values["current_hour"]
        if type(value) is not int or not 8 <= value <= 18:
            errors["current_hour"] = "Provide a whole hour from 08:00 to 18:00; partial hours are not supported."
    return errors


def parse_text(text):
    """Accept only explicit product, stock and clock expressions; ask on ambiguity."""
    text = text.lower()
    values, errors, covered = {}, {}, []
    products = {match.group().rstrip("s") for match in re.finditer(rf"\b{PRODUCT_WORD}\b", text)}
    if len(products) == 1:
        values["product"] = products.pop()
    elif len(products) > 1:
        errors["product"] = "Plan one product at a time. Which product and its stock should I use?"

    hours = []
    # Mask all clock expressions before looking for stock. Never truncate minutes.
    for match in re.finditer(r"(?<![\w.])[+-]?\d+(?::\d{2})(?::\d{2})?(?:\s*[ap]m)?\b", text):
        covered.append(match.span())
        token = match.group().strip()
        if not re.fullmatch(r"\d{1,2}:00", token):
            errors["current_hour"] = "Provide a whole hour from 08:00 to 18:00; partial hours are not supported."
        else:
            hours.append(int(token.split(":")[0]))
    clockless = text
    for start, end in reversed(covered):
        clockless = clockless[:start] + " " * (end - start) + clockless[end:]
    hour_pattern = rf"\b(?:at|hour(?:\s+is)?\s*[:=]?|it\s+is|it's)\s+({NUMBER})(?:\s*(am|pm))?(?![\w:]|\.\d)"
    for match in re.finditer(hour_pattern, clockless):
        covered.append(match.span())
        token, suffix = match.groups()
        if re.fullmatch(r"\d{1,2}", token):
            hour = int(token)
            if suffix and 1 <= hour <= 12:
                hour = hour % 12 + (12 if suffix == "pm" else 0)
            hours.append(hour)
        else:
            errors["current_hour"] = "Hour must be a whole integer from 8 to 18."
    if hours:
        if len(set(hours)) != 1:
            errors["current_hour"] = "Which single current hour should I use?"
        else:
            values["current_hour"] = hours[0]
    elif "current_hour" not in errors and re.search(r"\b(?:hour|it is|it's|at)\s+\S", clockless):
        errors["current_hour"] = "Please state the current hour explicitly, for example 14:00."

    stocks = []
    patterns = [
        rf"\b(?:we\s+(?:(?:only|still)\s+)?have|stock(?:\s+(?:is|of))?\s*[:=]?)\s+({NUMBER})(?![\w:]|\.\d)",
        rf"(?<![\w.:])({NUMBER})\s+(?:units?\s+of\s+)?{PRODUCT_WORD}\s+(?:left|in\s+stock|available)\b",
        rf"(?<![\w.:])({NUMBER})\s+(?:units?\s+)?(?:left|in\s+stock)\b",
    ]
    for pattern in patterns:
        for match in re.finditer(pattern, clockless):
            token = match.group(1)
            covered.append(match.span())
            if re.fullmatch(r"\+?\d+", token):
                stocks.append(int(token))
            else:
                errors["current_stock"] = "Stock must be a non-negative integer; do not quote numbers."
    if stocks:
        if len(set(stocks)) != 1:
            errors["current_stock"] = "Which single stock quantity should I use?"
        else:
            values["current_stock"] = stocks[0]
    elif "current_stock" not in errors and re.search(r"\b(?:we\s+(?:(?:only|still)\s+)?have|stock\s+(?:is|of))\s+\S", text):
        errors["current_stock"] = "Please state current stock as a non-negative integer, for example 'we have 4'."

    # Unknown named products must not silently reuse the previous product.
    unknown = re.search(r"(?<![\w.:])(?:\d+\s+(?:units?\s+of\s+)?|product\s*[:=]\s*)([a-z]+)\b", clockless)
    if unknown and unknown.group(1) not in {"units", "left", "in", "am", "pm", "at", "and", "or"}:
        if not re.fullmatch(PRODUCT_WORD, unknown.group(1)):
            errors["product"] = f"Unknown product '{unknown.group(1)}'. Choose croissant, baguette or muffin."
    if not products and not values.get("product"):
        unknown = re.search(r"\b(?:bake|about|for|plan|product)\s+(?:more\s+)?([a-z]+)\b", text)
        if unknown is None:
            unknown = re.match(r"\s*([a-z]+)(?:\s*[,;]|\s*[.!?]?\s*$)", text)
        common = {"more", "another", "a", "it", "that", "them", "production", "closing",
                  "again", "why", "explain", "hello", "hi", "help", "retry", "thanks", "now", "okay"}
        if unknown and unknown.group(1) not in common:
            errors["product"] = f"Unknown product '{unknown.group(1)}'. Choose croissant, baguette or muffin."

    errors.update(validate_values(values))
    remainder = list(text)
    for start, end in covered:
        remainder[start:end] = " " * (end - start)
    unexplained_number = bool(re.search(r"\d", "".join(remainder)))
    return values, errors, unexplained_number


class PlanningContext:
    """Confirmed real inputs and a separate, optional hypothetical scenario."""

    def __init__(self):
        self.actual = {}
        self.scenario = None
        self.errors = {}
        self.pending = list(FIELDS)
        self.ambiguous = False

    @property
    def active(self):
        return self.scenario if self.scenario is not None else self.actual

    def update(self, question, supplied=None):
        hypothetical = bool(re.search(r"\b(?:what if|suppose|hypothetical(?:ly)?)\b", question, re.I))
        restore = bool(re.search(r"\b(?:back to (?:the )?(?:actual|real)|actual (?:stock|inventory)|real (?:stock|inventory))\b", question, re.I))
        explanation = bool(re.match(r"\s*(?:why\b|explain\b|how (?:did|does|do|is|are)\b)", question, re.I))
        explicit_change = bool(re.search(r"\d+:\d+|\b(?:at\s+\d|we\s+have|stock\s+(?:is|of)|hour\s+\d)", question, re.I))
        if explanation and supplied is None and not hypothetical and not explicit_change:
            return self.problem()
        values, errors, unknown_number = parse_text(question)
        # A bare integer is safe only as a reply to one specifically requested field.
        if supplied is None and re.fullmatch(r"\s*\d+\s*[.!]?\s*", question) and len(self.pending) == 1:
            field = self.pending[0]
            if field in ("current_stock", "current_hour"):
                values[field] = int(re.search(r"\d+", question).group())
                errors.update(validate_values(values))
                unknown_number = False
        if supplied is not None:
            if not isinstance(supplied, dict) or set(supplied) != set(FIELDS):
                return "The planner requires product, current_stock and current_hour only."
            supplied_errors = validate_values(supplied)
            # Do not let structured data and the visible user message disagree.
            if errors or any(key in values and values[key] != value for key, value in supplied.items()):
                return "The message conflicts with the planner inputs. Submit one unambiguous scenario."
            values = dict(supplied)
            if isinstance(values["product"], str):
                values["product"] = values["product"].strip().lower()
            errors = supplied_errors
            unknown_number = False
            self.scenario = None
        elif restore:
            self.scenario = None
            self.errors.clear()
        elif hypothetical:
            self.scenario = dict(self.active)
        elif values or errors:
            self.scenario = None

        target = self.active
        new_product = values.get("product")
        if new_product and new_product != target.get("product"):
            target.pop("current_stock", None)
            self.errors.pop("current_stock", None)
        for field in values:
            self.errors.pop(field, None)
        target.update(values)
        for field, error in errors.items():
            target.pop(field, None)
            self.errors[field] = error
            if field == "product":
                target.pop("current_stock", None)
        # An ambiguous numeric change blocks reuse until the user clarifies it.
        if unknown_number and not explanation:
            self.ambiguous = True
            target.pop("current_stock", None)
            target.pop("current_hour", None)
        elif values or supplied is not None or restore:
            self.ambiguous = False
        self.pending = [field for field in FIELDS if field not in target]
        return self.problem()

    def problem(self):
        if self.ambiguous:
            return "Please clarify the product, stock and whole current hour. What does that number refer to?"
        if self.errors:
            return " ".join(dict.fromkeys(self.errors.values()))
        if self.pending:
            labels = {"product": "product (croissant, baguette or muffin)",
                      "current_stock": "current stock (a non-negative integer)",
                      "current_hour": "current hour (08:00 to 18:00, whole hours only)"}
            return "Please provide the " + " and ".join(labels[field] for field in self.pending) + "."
        return None

    def snapshot(self):
        return {"confirmed": dict(self.actual), "hypothetical": self.scenario is not None,
                "active": dict(self.active)}
