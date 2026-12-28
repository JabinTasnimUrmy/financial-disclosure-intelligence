import hashlib
import random
from datetime import date

VALUE = [
    "What was {company}'s {label} {when}?",
    "How much {label} did {company} report {when}?",
    "State the {label} of {company} {when}.",
]
CHANGE = [
    "By what percentage did {company}'s {label} change {when} compared with the year before?",
    "How strongly did the {label} of {company} grow or fall {when}, in percent of the prior year?",
]
OUTSIDE = ["Nestlé", "Siemens", "LVMH", "Novo Nordisk", "SAP", "ArcelorMittal", "TotalEnergies", "Allianz", "Airbus",
           "Unilever", "Roche", "Volkswagen", "Iberdrola", "Ferrari", "Spotify"]
TARGET = {"value": 600, "change": 250, "no_answer": 150}
DEVELOPMENT_SHARE = 0.3


def long_date(text):
    day = date.fromisoformat(text)
    return f"{day:%B} {day.day}, {day.year}"


def moment(kind, end):
    return f"at {long_date(end)}" if kind == "instant" else f"in the fiscal year ended {long_date(end)}"


def split_of(ticker, seed):
    number = int(hashlib.sha256(f"{seed}{ticker}".encode()).hexdigest(), 16) % 1000
    return "development" if number < DEVELOPMENT_SHARE * 1000 else "test"


def spread(options, count, choose):
    groups = {}
    for option in options:
        groups.setdefault(option["ticker"], []).append(option)
    for group in groups.values():
        choose.shuffle(group)
    order = sorted(groups)
    chosen = []
    while len(chosen) < count and any(groups.values()):
        choose.shuffle(order)
        for ticker in order:
            if groups[ticker] and len(chosen) < count:
                chosen.append(groups[ticker].pop())
    return chosen


def make_questions(companies, figures, evidence, seed=2026, target=None, prefix="Q", split=None):
    target = target or TARGET
    choose = random.Random(seed)
    names = {company["ticker"]: company["name"] for company in companies}
    latest = [figure for figure in figures if figure["is_latest"]]
    before = {(figure["ticker"], figure["measure"]): figure for figure in figures if not figure["is_latest"]}
    values, changes = [], []
    for figure in latest:
        key = (figure["ticker"], figure["measure"])
        proof = evidence.get((*key, figure["period_end"]), [])
        if not proof:
            continue
        words = {"company": names[figure["ticker"]], "label": figure["label"],
                 "when": moment(figure["kind"], figure["period_end"])}
        base = {"ticker": figure["ticker"], "measure": figure["measure"], "evidence": proof}
        values.append(base | {"type": "value", "answer": figure["value"], "unit": figure["unit"],
                              "question": choose.choice(VALUE).format(**words)})
        old = before.get(key)
        if old and old["value"] > 0 and figure["value"] > 0 and evidence.get((*key, old["period_end"])):
            change = (figure["value"] / old["value"] - 1) * 100
            changes.append(base | {"type": "change", "answer": round(change, 2), "unit": "percent",
                                   "question": choose.choice(CHANGE).format(**words)})
    missing = []
    for figure in latest:
        end = date.fromisoformat(figure["period_end"])
        old_end = date(end.year - 12, end.month, min(end.day, 28)).isoformat()
        words = {"company": names[figure["ticker"]], "label": figure["label"], "when": moment(figure["kind"], old_end)}
        missing.append({"ticker": figure["ticker"], "measure": figure["measure"], "evidence": [], "type": "no_answer",
                        "answer": None, "unit": None, "question": choose.choice(VALUE).format(**words)})
        other = choose.choice([name for name in OUTSIDE if name not in names.values()])
        words |= {"company": other, "when": moment(figure["kind"], figure["period_end"])}
        missing.append(missing[-1] | {"ticker": f"outside:{other}", "question": choose.choice(VALUE).format(**words)})
    chosen = (spread(values, target["value"], choose) + spread(changes, target["change"], choose)
              + spread(missing, target["no_answer"], choose))
    questions, seen = [], set()
    for question in chosen:
        if question["question"] in seen:
            continue
        seen.add(question["question"])
        questions.append({"question_id": f"{prefix}{len(questions) + 1:04}", **question,
                          "split": split or split_of(question["ticker"], seed)})
    return questions
