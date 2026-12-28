import json
import random
import re

from disclosure import settings
from disclosure.changes import compare_reports, content_words, key
from disclosure.explain import explain_company
from disclosure.sentences import read_sentences

SEED, EACH = 2026, 4
DEVELOPMENT = {"C", "GE", "INTC", "MCD", "MS", "AMZN", "AAPL", "NVDA"}
HAPPENED = {
    "experience": "experienced", "face": "faced", "incur": "incurred", "suffer": "suffered", "encounter": "encountered",
    "lose": "lost", "become": "become", "fail": "failed", "be subject to": "been subject to", "be required to": "been required to",
}
POSSIBLE = re.compile(rf"\b(may|could|might) ({'|'.join(HAPPENED)})\b")
ROUTINE = [("for example", "for instance"), ("approximately", "about"), ("such as", "for example"), ("in addition", "additionally"), ("in order to", "to")]
MEANINGFUL = ("happened", "added", "dropped")
KINDS = {"happened": "edited", "added": "new", "dropped": "removed"}
RESULT = settings.MEASURED


def make_real(text):
    return POSSIBLE.sub(lambda found: f"have {HAPPENED[found.group(2)]}", text, count=1)


def reword(text):
    for old, new in ROUTINE:
        found = re.search(rf"\b{old}\b", text, re.IGNORECASE)
        if found:
            new = new.capitalize() if found.group()[0].isupper() else new
            return text[: found.start()] + new + text[found.end() :]
    return text


def other_number(text):
    return re.sub(r"\b(20[12])(\d)\b", lambda found: found.group(1) + str((int(found.group(2)) + 1) % 10), text)


def long_enough(rows):
    return len(content_words(" ".join(row["text"] for row in rows))) >= 14


def plant(old, new, foreign, chance):
    known = {key(row["text"]) for row in old}
    stable = [place for place, row in enumerate(new) if row["section"] == "1A" and key(row["text"]) in known and len(row["text"]) > 70]
    chance.shuffle(stable)
    used, planted, new, old = set(), [], [dict(row) for row in new], [dict(row) for row in old]

    def take(fits):
        for place in stable:
            if place not in used and fits(new[place]["text"]):
                used.add(place)
                return place
        return None

    for name, fits, change in (
        ("happened", POSSIBLE.search, make_real), ("reworded", lambda text: reword(text) != text, reword),
        ("new date", lambda text: other_number(text) != text, other_number),
    ):
        for _ in range(EACH):
            place = take(fits)
            if place is not None:
                before = new[place]["text"]
                new[place]["text"] = change(before)
                planted.append({"name": name, "old": before, "new": new[place]["text"]})
    texts = {row["text"] for row in new}
    for _ in range(EACH):
        start = chance.randrange(len(foreign) - 3)
        rows = foreign[start : start + 2]
        if long_enough(rows) and not texts & {row["text"] for row in rows}:
            at = chance.randrange(1, len(new))
            new[at:at] = [{**row, "section": "1A", "paragraph": -start - 1} for row in rows]
            planted.append({"name": "added", "old": "", "new": " ".join(row["text"] for row in rows)})
        start = chance.randrange(len(foreign) - 3)
        rows = foreign[start : start + 2]
        if long_enough(rows):
            at = chance.randrange(1, len(old))
            old[at:at] = [{**row, "section": "1A", "paragraph": -start - 1} for row in rows]
            planted.append({"name": "dropped", "old": " ".join(row["text"] for row in rows), "new": ""})
    return old, new, planted


def shares_text(change, row):
    first, second = (content_words(f"{one['old']} {one['new']}") for one in (change, row))
    return len(first & second) >= 0.6 * min(len(first), len(second))


def look_up(change, candidates):
    if change["old"] and change["new"]:
        return next((row for row in candidates if row["kind"] == "edited" and row["new"] == change["new"]), None)
    return next((row for row in candidates if row["kind"] == KINDS[change["name"]] and shares_text(change, row)), None)


def share(rows, good):
    rows = list(rows)
    return round(100 * sum(map(good, rows)) / len(rows), 1) if rows else None


def measure(model=None, warehouse=None, companies=None, asked=120, left_out=DEVELOPMENT):
    chance = random.Random(SEED)
    folders = sorted(path.parent.name for path in settings.PREVIOUS.glob("*/about.json"))
    reports = {}
    planted_all = []
    for number, ticker in enumerate(folders, 1):
        old, new = (read_sentences((base / ticker / "report.htm").read_bytes()) for base in (settings.PREVIOUS, settings.RAW))
        reports[ticker] = [row for row in new if row["section"] == "1A"]
        giver = reports[folders[number - 2]] if number > 1 else None
        if ticker in left_out or not giver or len(giver) < 20:
            continue
        old, new, planted = plant(old, new, giver, chance)
        candidates = compare_reports(old, new, model)["candidates"]
        for change in planted:
            row = look_up(change, candidates)
            planted_all.append(change | {"ticker": ticker, "found": row is not None, "row": row})
        print(f"{number:3}/{len(folders)}  {ticker:6} {sum(one['found'] for one in planted_all if one['ticker'] == ticker):2} of {len(planted):2} planted changes reached the list", flush=True)
    names = ("happened", "added", "dropped", "reworded", "new date")
    result = {
        "planted": len(planted_all), "companies": len({one["ticker"] for one in planted_all}),
        "found": {name: {"count": sum(one["name"] == name for one in planted_all), "share": share((one for one in planted_all if one["name"] == name), lambda one: one["found"])} for name in names},
    }
    if warehouse:
        result["judged"] = judge(warehouse, companies, planted_all, chance, asked)
    RESULT.parent.mkdir(exist_ok=True)
    RESULT.write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))
    return result


def judge(warehouse, companies, planted, chance, asked):
    found = [one for one in planted if one["found"]]
    serious = [one for one in found if one["name"] in MEANINGFUL]
    routine = [one for one in planted if one["name"] not in MEANINGFUL]
    sample = chance.sample(serious, min(len(serious), asked * 2 // 3)) + chance.sample(routine, min(len(routine), asked // 3))
    by_company = {}
    for number, one in enumerate(sample, 1):
        kind = KINDS.get(one["name"], "edited")
        by_company.setdefault(one["ticker"], []).append({"id": number, "kind": kind, "old": one["old"], "new": one["new"], "name": one["name"]})
    answers = {}
    for ticker, changes in by_company.items():
        before = json.loads((settings.PREVIOUS / ticker / "about.json").read_text())["period_end"]
        answers |= explain_company(warehouse, companies[ticker], before, changes)
    rows = [(change["name"], answers[change["id"]]["importance"]) for changes in by_company.values() for change in changes if change["id"] in answers]
    return {
        "asked": len(sample), "answered": len(rows),
        "important_kept": share((row for row in rows if row[0] in MEANINGFUL), lambda row: row[1] >= 2),
        "routine_dropped": share((row for row in rows if row[0] not in MEANINGFUL), lambda row: row[1] < 2),
    }
