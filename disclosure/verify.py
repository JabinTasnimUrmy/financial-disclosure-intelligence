import re

from disclosure.answering import NUMBER

SCALE_WORDS = {
    "trillion": 1e12, "tn": 1e12, "billion": 1e9, "bn": 1e9, "b": 1e9, "million": 1e6, "mn": 1e6, "m": 1e6,
    "thousand": 1e3, "k": 1e3,
}
AFTER = re.compile(r"[\s-]*(%|percent\b|per cent\b|trillion\b|tn\b|billion\b|bn\b|b\b|million\b|mn\b|m\b|thousand\b|k\b)", re.I)
MORE = re.compile(r"\b(more than|over|above|exceed(s|ed|ing)?|at least|surpass(es|ed|ing)?|topp(ed|ing))\W*$", re.I)
LESS = re.compile(r"\b(less than|under|below|at most|fewer than)\W*$", re.I)
ABOUT = re.compile(r"\b(about|around|roughly|approximately|nearly|almost|some|close to|circa)\W*$", re.I)


def read_amount(quote, printed):
    number = NUMBER.search(printed)
    text = number.group().rstrip(",") if number else ""
    place = re.search(rf"(?<![\d.,]){re.escape(text)}(?!\d|[.,]\d)", quote) if text else None
    if place is None:
        return None
    start, end = place.span()
    after = AFTER.match(quote, end)
    word = after.group(1).lower() if after else ""
    percent = word in ("%", "percent", "per cent")
    scale = SCALE_WORDS.get(word, 1)
    decimals = len(text.split(".")[1]) if "." in text else 0
    return {
        "value": float(text.replace(",", "")) * scale, "unit": scale * 10**-decimals, "percent": percent, "scale": scale,
        "digits": decimals, "span": (start, end), "limit": limit(quote[:start]) or "exact",
    }


def limit(before):
    before = before.rstrip(" $€£")
    return next((name for name, pattern in (("more", MORE), ("less", LESS), ("about", ABOUT)) if pattern.search(before)), None)


def agrees(amount, actual):
    if amount["limit"] == "more":
        return actual > amount["value"]
    if amount["limit"] == "less":
        return actual < amount["value"]
    room = max(amount["unit"] / 2, 0.1 if amount["percent"] else 0)
    if amount["limit"] == "about":
        room = max(room, abs(amount["value"]) * 0.03)
    return abs(actual - amount["value"]) <= room * (1 + 1e-9) + 1e-9


def money(value, currency="USD"):
    mark = {"USD": "$", "EUR": "€"}.get(currency, f"{currency} ")
    size, sign = abs(value), "−" if value < 0 else ""
    if size >= 1e12:
        return f"{sign}{mark}{size / 1e12:,.2f} trillion"
    if size >= 1e9:
        return f"{sign}{mark}{size / 1e9:,.2f} billion"
    if size >= 1e6:
        return f"{sign}{mark}{size / 1e6:,.1f} million"
    return f"{sign}{mark}{size:,.2f}"


def percent(value):
    return f"{'−' if value < 0 else ''}{abs(value):,.1f}%"


def capital(text):
    return text[:1].upper() + text[1:]
