import re
from datetime import date

from disclosure.answering import NUMBER
from disclosure.claims import DATE
from disclosure.verify import agrees, read_amount

UP = re.compile(r"\b(rose|risen|rise|rises|grew|grown|growth|increased?|increases|higher|up|climbed|jumped|surged|gained?|expanded)\b", re.I)
DOWN = re.compile(r"\b(fell|fallen|falls?|decreased?|decreases|declined?|declines|lower|down|dropped|shrank|shrunk|slipped|reduced|contracted)\b", re.I)
YEAR = re.compile(r"\b20\d{2}\b")
NAME_WITH_NUMBER = re.compile(r"\b[A-Za-z]+-?\d[\w-]*")
DAY = re.compile(r"\b(?:January|February|March|April|May|June|July|August|September|October|November|December) \d{1,2}\b,?")
IN_ORDER = re.compile(r"[^;]*?\brespectively\b")
HEADER = re.compile(r"\s*(?:FY ?)?(20\d{2})\s*")
NEGATIVE = re.compile(r"\bnegative\b|(?<!\d)[-\u2212](?=\d)", re.I)
SCALES = (1, 1e3, 1e6, 1e9, 1e12)


def amounts(text):
    rest = NAME_WITH_NUMBER.sub(" ", DATE.sub(" ", text))
    found = [read_amount(rest, printed) for printed in dict.fromkeys(NUMBER.findall(rest))]
    return [one for one in found if one]


def years_of(end):
    day = date.fromisoformat(end)
    return {day.year} | ({day.year - 1} if day.month <= 5 else set())


def printed_in(amount, text):
    printed = [float(number.replace(",", "").rstrip(",")) for number in NUMBER.findall(text)]
    return any(agrees(amount, number * scale) for number in printed for scale in ((1,) if amount["percent"] else SCALES))


def points_for(amount, series):
    found = []
    for point in series["points"]:
        value, change = point["value"], point["change"]
        if amount["percent"]:
            if change is not None and agrees(amount, abs(change)):
                found.append((point, change))
            if point.get("share") is not None and agrees(amount, abs(point["share"])):
                found.append((point, None))
            if series["basis"] != "value" and agrees(amount, abs(value)):
                found.append((point, value if series["basis"] == "change" else None))
        elif series["basis"] == "value" and agrees(amount, abs(value)):
            found.append((point, None))
    return found


def named(text, names):
    return [name for name in names if re.search(rf"(?<!\w){re.escape(name)}(?!\w)", text)]


def dated_numbers(text):
    found = {}

    def keep(printed, year):
        found.setdefault(printed.rstrip(",").strip(), set()).add(int(year))

    for part in re.split(r"(?<=[a-z\d%)])\.\s", DAY.sub(" ", text)):
        for match in IN_ORDER.finditer(part):
            years = YEAR.findall(match.group())
            numbers = [one for one in NUMBER.findall(YEAR.sub(" ", match.group())) if one.strip(",")]
            if len(years) > 1 and len(numbers) == len(years) == len(set(years)):
                for printed, year in zip(numbers, years):
                    keep(printed, year)
    columns, width = {}, 0
    for line in text.split("\n"):
        cells = line.split("|")
        years = {place: match.group(1) for place, cell in enumerate(cells) if (match := HEADER.fullmatch(cell))}
        if len(years) > 1:
            columns, width = years, len(cells)
        elif len(cells) == width:
            for place, year in columns.items():
                for printed in NUMBER.findall(cells[place]):
                    keep(printed, year)
        elif len(cells) > 1:
            columns, width = {}, 0
    return found


def years_in_text(amount, proof):
    years = set()
    for one in proof:
        dated = dated_numbers(one["text"]) if one["kind"] == "passage" else {}
        for printed in NUMBER.findall(one["text"]):
            name = printed.rstrip(",")
            if name.replace(",", "").replace(".", "").isdigit() and printed_in(amount, name):
                if name not in dated:
                    return None
                years |= dated[name]
    return years or None


def problem(text, proof, names=()):
    texts = " ".join(f"{one['title']} {one['text']}" for one in proof).lower()
    foreign = [name for name in named(text, names) if name.lower() not in texts]
    if foreign:
        return f"The evidence is not about {foreign[0]}."
    found = amounts(text)
    if any(not printed_in(amount, " ".join(one["text"] for one in proof)) for amount in found):
        return "A number of the sentence is not in its evidence."
    series = [one for one in proof if one["kind"] == "series"]
    other = " ".join(one["text"] for one in proof if one["kind"] != "series")
    matches = [[hit for one in series for hit in points_for(amount, one)] for amount in found if not printed_in(amount, other)]
    matches = [hits for hits in matches if hits]
    years = {int(year) for year in YEAR.findall(text)}
    if years and matches and not any(years & years_of(point["end"]) for hits in matches for point, _ in hits):
        return "The number belongs to another period."
    if years and not matches:
        placed = [years_in_text(amount, proof) for amount in found]
        if placed and all(placed) and not any(years & one for one in placed):
            return "The number belongs to another year."
    if NEGATIVE.search(text):
        return ""
    up, down = bool(UP.search(text)), bool(DOWN.search(text))
    if up != down:
        for hits in matches:
            changes = [change for _, change in hits]
            if None not in changes and all((change < 0) == up for change in changes if change):
                return "The evidence shows the opposite direction."
    return ""
