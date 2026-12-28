import difflib
import json
import math
import re
from collections import Counter, defaultdict

import numpy as np

from disclosure import settings
from disclosure.sentences import WORD, read_sentences

SMALL = set(
    "a an and are as at be been being by for from has have had he her his i in into is it its of on or our ours she so "
    "such that the their them there these they this those to was we were which who will with you your also any all other "
    "including include includes certain various upon within through during between among each more most than then when "
    "where while whether both not no nor only own same can could may might would should must do does did if but about "
    "company companies fiscal year years quarter ended january february march april may june july august september "
    "october november december well additional addition additionally however example instance approximately about order".split()
)
STRONG_WORDS = [
    (3.0, re.compile(r"\b(have|has|had) (experienced|been|faced|suffered|incurred|identified|received|become)\b", re.I)),
    (3.0, re.compile(r"\b(investigat\w+|subpoena\w*|lawsuit\w*|litigation|antitrust|breach\w*|incident\w*|bankrupt\w*|default\w*)\b", re.I)),
    (2.5, re.compile(r"\b(terminat\w+|discontinu\w+|no longer|ceas\w+|divest\w+|restructur\w+|layoff\w*|workforce reduction|impair\w+|recall\w*)\b", re.I)),
    (2.0, re.compile(r"\b(tariff\w*|export control\w*|sanction\w*|geopolitic\w*|generative|artificial intelligence|agentic|diversity|inclusion|climate)\b", re.I)),
    (1.5, re.compile(r"\b(material\w*|significant\w*|substantial\w*|adverse\w*|depend\w*|rely|relies|sole|concentrat\w+|exclusive\w*)\b", re.I)),
    (1.5, re.compile(r"\b(may|might|could|not|never|expect\w*|intend\w*|commit\w*)\b", re.I)),
]
SAME, EDITED, NEW, REMOVED = "s", "e", "n", "r"
MOST = {"new": 24, "removed": 16, "edited": 20}
POSSIBLE = {"may", "might", "could"}
REAL = {"have", "has", "had", "was", "were", "did", "is", "are"}
LONGEST = 900


def terms(text):
    return [word.lower().replace("’", "'") for word in WORD.findall(text)]


def key(text):
    return " ".join("0" if any(letter.isdigit() for letter in word) else word for word in terms(text))


def content_words(text):
    return {word for word in key(text).split() if word not in SMALL and word != "0" and len(word) > 1}


def match_exactly(old, new):
    places = defaultdict(list)
    for place, row in enumerate(old):
        places[key(row["text"])].append(place)
    pairs = {}
    for place, row in enumerate(new):
        found = places.get(key(row["text"]))
        if found:
            pairs[place] = found.pop(0)
    return pairs


def match_by_words(old, new, pairs):
    old_words, new_words = ([content_words(row["text"]) for row in rows] for rows in (old, new))
    counts = Counter(word for words in old_words + new_words for word in words)
    total = len(old) + len(new)
    weight = {word: math.log(1 + total / count) for word, count in counts.items()}
    size = [[sum(weight[word] for word in words) or 1.0 for words in side] for side in (old_words, new_words)]
    index = defaultdict(list)
    for place, words in enumerate(old_words):
        for word in words:
            index[word].append(place)
    taken, scores, covered_new, covered_old = set(pairs.values()), [], set(), set()
    for place, words in enumerate(new_words):
        shared = defaultdict(float)
        for word in words:
            if len(index[word]) <= 120:
                for other in index[word]:
                    shared[other] += weight[word]
        for other, common in shared.items():
            if place not in pairs and common / size[1][place] >= 0.88:
                covered_new.add(place)
            if other not in taken and common / size[0][other] >= 0.88:
                covered_old.add(other)
            alike = 2 * common / (size[0][other] + size[1][place])
            if place not in pairs and other not in taken and alike >= 0.5:
                scores.append((alike, place, other))
    edited = {}
    for alike, place, other in sorted(scores, reverse=True):
        if place not in edited and other not in taken:
            edited[place] = other
            taken.add(other)
    return edited, covered_new, covered_old


def match_by_meaning(old, new, edited, only_new, only_old, model, closest=0.87):
    if not only_new or not only_old or model is None:
        return dict.fromkeys(only_new, 0.5), dict.fromkeys(only_old, 0.5)
    vectors = model.embed([settings.PASSAGE_PREFIX + rows[place]["text"][:1200] for rows, places in ((new, only_new), (old, only_old)) for place in places])
    matrix = np.asarray(vectors, np.float32)
    matrix /= np.linalg.norm(matrix, axis=1, keepdims=True)
    near = matrix[: len(only_new)] @ matrix[len(only_new) :].T
    best_new = dict(zip(only_new, near.max(axis=1).tolist()))
    best_old = dict(zip(only_old, near.max(axis=0).tolist()))
    for row, column in zip(*np.unravel_index(np.argsort(-near, axis=None), near.shape)):
        if near[row, column] < closest:
            break
        place, other = only_new[row], only_old[column]
        if place not in edited and other not in edited.values():
            edited[place] = other
    return best_new, best_old


def changed_words(old, new):
    first, second = terms(old), terms(new)
    gone, come = [], []
    for step, a, b, c, d in difflib.SequenceMatcher(None, first, second, autojunk=False).get_opcodes():
        if step != "equal":
            gone += first[a:b]
            come += second[c:d]
    return gone, come


def strength(text):
    return sum(points for points, pattern in STRONG_WORDS if pattern.search(text))


def edit_score(old, new):
    gone, come = changed_words(old, new)
    heavy = [word for word in gone + come if word not in SMALL and not any(letter.isdigit() for letter in word)]
    turned = strength(" ".join(come)) + strength(" ".join(gone))
    if POSSIBLE & set(gone) and REAL & set(come) and not POSSIBLE & set(come):
        turned += 8
    if POSSIBLE & set(come) and REAL & set(gone) and not POSSIBLE & set(gone):
        turned += 4
    if not heavy and not turned:
        return 0.0
    return turned + min(len(heavy), 12) * 0.35


def runs(places, rows):
    groups = []
    for place in sorted(places):
        last = groups[-1] if groups else None
        if last and place == last[-1] + 1 and rows[place]["paragraph"] - rows[last[-1]]["paragraph"] <= 1 and len(last) < 6:
            last.append(place)
        else:
            groups.append([place])
    return groups


def shorten(text):
    if len(text) <= LONGEST:
        return text
    return text[:LONGEST].rsplit(" ", 1)[0] + " …"


def compare_reports(old, new, model=None):
    pairs = match_exactly(old, new)
    edited, covered_new, covered_old = match_by_words(old, new, pairs)
    used = set(pairs.values()) | set(edited.values())
    only_new = [place for place in range(len(new)) if place not in pairs and place not in edited and place not in covered_new]
    only_old = [place for place in range(len(old)) if place not in used and place not in covered_old]
    best_new, best_old = match_by_meaning(old, new, edited, only_new, only_old, model)
    only_new = [place for place in only_new if place not in edited]
    only_old = [place for place in only_old if place not in edited.values()]
    lines, line_new, line_old = draw_lines(old, new, pairs, edited, set(only_new), set(only_old))
    found = []
    for place, other in edited.items():
        score = edit_score(old[other]["text"], new[place]["text"])
        if score:
            found.append({"kind": "edited", "score": score, "line": line_new[place], "section": new[place]["section"],
                          "old": old[other]["text"], "new": new[place]["text"]})
    for kind, places, rows, best, at in (("new", only_new, new, best_new, line_new), ("removed", only_old, old, best_old, line_old)):
        for group in runs(places, rows):
            text = " ".join(rows[place]["text"] for place in group)
            size = len(content_words(text))
            if size < 5:
                continue
            novelty = 1 - sum(best[place] for place in group) / len(group)
            score = strength(text) + 8 * novelty + min(size, 60) / 15
            found.append({"kind": kind, "score": score, "line": at[group[0]], "section": rows[group[0]]["section"],
                          "old": text if kind == "removed" else "", "new": text if kind == "new" else ""})
    chosen, seen = [], []
    for kind, most in MOST.items():
        kept = 0
        for row in sorted((row for row in found if row["kind"] == kind), key=lambda row: -row["score"]):
            words = content_words(f"{row['old']} {row['new']}")
            if kept == most:
                break
            if any(len(words & other) > 0.8 * min(len(words), len(other)) for name, other in seen if name == kind):
                continue
            seen.append((kind, words))
            chosen.append(row)
            kept += 1
    chosen.sort(key=lambda row: row["line"])
    for number, row in enumerate(chosen, 1):
        row |= {"id": number, "score": round(row["score"], 2), "old": shorten(row["old"]), "new": shorten(row["new"])}
    return {"lines": lines, "candidates": chosen}


def draw_lines(old, new, pairs, edited, only_new, only_old):
    lines, line_new, line_old = [], {}, {}
    anchor = {other: place for place, other in (pairs | edited).items()}
    waiting = defaultdict(list)
    last = -1
    for other in range(len(old)):
        if other in anchor:
            last = anchor[other]
        elif other in only_old:
            waiting[last].append(other)
    for place in range(-1, len(new)):
        if place >= 0:
            line_new[place] = len(lines)
            lines.append(NEW if place in only_new else EDITED if place in edited else SAME)
        for other in waiting.get(place, []):
            line_old[other] = len(lines)
            lines.append(REMOVED)
    return "".join(lines), line_new, line_old


def compare_all(model):
    folders = sorted(path.parent for path in settings.PREVIOUS.glob("*/about.json"))
    if not folders:
        raise SystemExit("The reports of the year before are missing. Run the download first.")
    settings.CHANGES.mkdir(parents=True, exist_ok=True)
    for number, folder in enumerate(folders, 1):
        target = settings.CHANGES / f"{folder.name}.json"
        if target.exists():
            continue
        try:
            old, new = (read_sentences((base / folder.name / "report.htm").read_bytes()) for base in (settings.PREVIOUS, settings.RAW))
            found = compare_reports(old, new, model)
        except Exception as error:
            print(f"{number:3}/{len(folders)}  {folder.name:6} PROBLEM: {type(error).__name__} {error}", flush=True)
            continue
        found |= {"ticker": folder.name, "sentences_before": len(old), "sentences_now": len(new)}
        target.write_text(json.dumps(found, ensure_ascii=False))
        count = Counter(found["lines"])
        print(f"{number:3}/{len(folders)}  {folder.name:6} {len(new):5} sentences  {count[SAME]:5} the same  {count[EDITED]:4} edited  "
              f"{count[NEW]:4} new  {count[REMOVED]:4} removed  {len(found['candidates']):3} candidates", flush=True)
