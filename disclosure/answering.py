import json
import re
from collections import defaultdict


AUDITED = {"8", "FS"}


def words(text):
    return re.findall(r"[a-z]+", text.lower())


def join_rankings(rankings, sections, constant=5, audited_weight=0.3):
    points = defaultdict(float)
    for ranking in rankings:
        for place, chunk in enumerate(ranking, 1):
            points[chunk] += 1 / (constant + place)
    for chunk in points:
        points[chunk] *= 1 + audited_weight * (sections[chunk] in AUDITED)
    return sorted(points, key=lambda chunk: (-points[chunk], chunk))


def read_answer(reply):
    content = reply["choices"][0]["message"].get("content") or ""
    if isinstance(content, list):
        content = "".join(part.get("text", "") for part in content if part.get("type") == "text")
    start, end = content.find("{"), content.rfind("}")
    try:
        fields = json.loads(content[start : end + 1])
    except ValueError:
        return None
    return fields if isinstance(fields, dict) else None


NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
