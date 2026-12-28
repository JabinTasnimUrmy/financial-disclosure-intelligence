import re
from datetime import date
from decimal import Decimal, InvalidOperation

from lxml import html

BLOCKS = {"address", "blockquote", "body", "center", "div", "dd", "dl", "dt", "form", "h1", "h2", "h3", "h4", "h5", "h6",
          "hr", "li", "ol", "p", "pre", "section", "table", "ul"}
SKIPPED = {"head", "script", "style", "ix:header", "title"}
HEADING = re.compile(r"^\W*(?:part\s+[iv]+\W+)?item\s*(\d{1,2}\s?[abc]?)\b[\s.:|\u2013\u2014-]*(.*)$", re.IGNORECASE)
HIDDEN = re.compile(r"display\s*:\s*none", re.IGNORECASE)
SECTION_NAMES = {
    "1": "Business", "1A": "Risk Factors", "1B": "Unresolved Staff Comments", "1C": "Cybersecurity", "2": "Properties",
    "3": "Legal Proceedings", "4": "Mine Safety Disclosures", "5": "Market for Common Equity", "6": "Reserved",
    "7": "Management's Discussion and Analysis", "7A": "Market Risk", "8": "Financial Statements",
    "9": "Changes in Accountants", "9A": "Controls and Procedures", "9B": "Other Information",
    "9C": "Foreign Jurisdictions", "10": "Directors and Governance", "11": "Executive Compensation",
    "12": "Security Ownership", "13": "Related Transactions", "14": "Accountant Fees", "15": "Exhibits", "16": "Summary",
}
FOREIGN_NAMES = {
    "1": "Directors and Advisers", "2": "Offer Statistics", "3": "Key Information", "4": "Information on the Company",
    "4A": "Unresolved Staff Comments", "5": "Operating and Financial Review", "6": "Directors and Employees",
    "7": "Major Shareholders", "8": "Financial Information", "9": "Offer and Listing", "10": "Additional Information",
    "11": "Market Risk", "12": "Other Securities", "13": "Defaults", "14": "Changes to Holders' Rights",
    "15": "Controls and Procedures", "16": "Governance", "17": "Financial Statements", "18": "Financial Statements",
    "19": "Exhibits",
}
FOREIGN = "20-F "
STATEMENTS = "FS"
REPORT_TEXT = "Report"
MIN_SECTION_LETTERS = 1000
PAGE_FURNITURE = re.compile(r"^(?:table of contents|\W*(?:page\s+)?[ivxl\d]{1,5}\W*)$", re.IGNORECASE)


def clean(text):
    text = re.sub(r"[\s\u00a0\u200b]+", " ", text).strip()
    return re.sub(r"\(\s+", "(", re.sub(r"\s+([),%;])", r"\1", text))


def local(name):
    return name.rsplit("}", 1)[-1].rsplit(":", 1)[-1].lower()


def read_contexts(root):
    contexts = {}
    for element in root.iter():
        if not isinstance(element.tag, str) or local(element.tag) != "context":
            continue
        found = {"start": None, "end": None, "total": True}
        for part in element.iter():
            if not isinstance(part.tag, str):
                continue
            name = local(part.tag)
            if name in ("explicitmember", "typedmember"):
                found["total"] = False
            elif name == "startdate":
                found["start"] = date.fromisoformat(part.text.strip()[:10])
            elif name in ("enddate", "instant"):
                found["end"] = date.fromisoformat(part.text.strip()[:10])
        contexts[element.get("id")] = found
    return contexts


def read_units(root):
    units = {}
    for element in root.iter():
        if isinstance(element.tag, str) and local(element.tag) == "unit":
            parts = [part.text.strip().split(":")[-1] for part in element.iter()
                     if isinstance(part.tag, str) and local(part.tag) == "measure" and part.text]
            units[element.get("id")] = "/".join(parts)
    return units


def facts_of_report(reader, about):
    concepts = {}
    units = read_units(reader.root)
    for part in reader.root.iter():
        if not isinstance(part.tag, str) or part.tag.lower() != "ix:nonfraction":
            continue
        context, value = reader.contexts.get(part.get("contextref")), read_number(part)
        prefix, _, name = (part.get("name") or "").partition(":")
        if not name or not context or not context["total"] or not context["end"] or value is None:
            continue
        entry = {"accn": about["accession"], "end": context["end"].isoformat(), "val": float(value)}
        if context["start"]:
            entry["start"] = context["start"].isoformat()
        unit = units.get(part.get("unitref"), "")
        concepts.setdefault(prefix, {}).setdefault(name, {"units": {}})["units"].setdefault(unit, []).append(entry)
    return {"facts": concepts}


def read_number(element):
    text = clean("".join(element.itertext())).replace(",", "")
    style = (element.get("format") or "").lower()
    if "zero" in style or text in ("-", "\u2014", "\u2013"):
        return Decimal(0)
    if "nodecimal" in style or "comma-decimal" in style:
        return None
    try:
        value = Decimal(text) * Decimal(10) ** int(element.get("scale") or 0)
    except (InvalidOperation, ValueError):
        return None
    return -value if element.get("sign") == "-" else value


class ReportReader:
    def __init__(self, content):
        self.root = html.fromstring(content, parser=html.HTMLParser(huge_tree=True, encoding="utf-8"))
        self.contexts = read_contexts(self.root)
        self.blocks = []
        self.with_blocks = set()
        for element in self.root.iter(*BLOCKS):
            for parent in element.iterancestors():
                if parent in self.with_blocks:
                    break
                self.with_blocks.add(parent)

    def read(self):
        body = self.root.find(".//body")
        self.walk(body if body is not None else self.root)
        return self.blocks

    def facts_in(self, elements):
        found = []
        for element in elements:
            for part in element.iter():
                if isinstance(part.tag, str) and part.tag.lower() == "ix:nonfraction":
                    context = self.contexts.get(part.get("contextref"))
                    value = read_number(part)
                    if context and context["total"] and context["end"] and value is not None:
                        found.append(
                            {
                                "tag": part.get("name"),
                                "start": context["start"].isoformat() if context["start"] else None,
                                "end": context["end"].isoformat(),
                                "value": float(value),
                            }
                        )
        return found

    def add(self, kind, text, elements):
        text = clean(text)
        if text and not PAGE_FURNITURE.match(text):
            self.blocks.append({"kind": kind, "text": text, "facts": self.facts_in(elements)})

    def walk(self, element):
        if not isinstance(element.tag, str) or element.tag.lower() in SKIPPED or HIDDEN.search(element.get("style") or ""):
            return
        if element.tag == "table" and element.find(".//table") is None:
            self.read_table(element)
            return
        if element not in self.with_blocks:
            self.add("text", "".join(element.itertext()), [element])
            return
        line, parts = [element.text or ""], []
        for child in element:
            if isinstance(child.tag, str) and (child.tag in BLOCKS or child in self.with_blocks or child.tag in SKIPPED):
                self.add("text", "".join(line), parts)
                line, parts = [], []
                self.walk(child)
            elif isinstance(child.tag, str) and not HIDDEN.search(child.get("style") or ""):
                line.append("\n" if child.tag == "br" else "".join(child.itertext()))
                parts.append(child)
            line.append(child.tail or "")
        self.add("text", "".join(line), parts)

    def read_table(self, table):
        rows, facts = [], []
        for row in table.iter("tr"):
            cells = []
            for cell in row.iterchildren("td", "th"):
                text = clean(" ".join(cell.itertext()))
                if not text:
                    continue
                if cells and (cells[-1] in ("$", "€", "(", "$(") or text in (")", "%", ")%")):
                    cells[-1] = clean(cells[-1] + text)
                else:
                    cells.append(text)
            if cells:
                rows.append(" | ".join(cells))
                facts.append(self.facts_in([row]))
        if rows:
            self.blocks.append({"kind": "table", "rows": rows, "row_facts": facts, "text": "\n".join(rows),
                                "facts": [fact for found in facts for fact in found]})


def mark_sections(blocks, form="10-K"):
    foreign = form == "20-F"
    known = FOREIGN_NAMES if foreign else SECTION_NAMES
    headings = []
    for index, block in enumerate(blocks):
        first = block["rows"][0] if block["kind"] == "table" and len(block["rows"]) == 1 else block["text"]
        if block["kind"] == "table" and len(block["rows"]) > 1 or len(first) > 200:
            continue
        match = HEADING.match(first)
        if match and match.group(1).replace(" ", "").upper() in known:
            headings.append((index, match.group(1).replace(" ", "").upper()))
    borders = [index for index, _ in headings] + [len(blocks)]
    names = dict(headings)
    for number, start in enumerate(borders[:-1]):
        letters = sum(len(block["text"]) for block in blocks[start + 1 : borders[number + 1]])
        if letters < MIN_SECTION_LETTERS:
            names.pop(start)
    current = REPORT_TEXT if foreign and not names else "Front"
    for index, block in enumerate(blocks):
        if index in names:
            current = f"{FOREIGN}{names[index]}" if foreign else names[index]
        if (foreign or current in ("15", "16")) and block["kind"] == "table" and len(block["facts"]) >= 5:
            current = STATEMENTS
        block["section"] = current
    return blocks


def section_title(section):
    if section == STATEMENTS:
        return "Financial Statements"
    if section == REPORT_TEXT:
        return "Annual report"
    if section.startswith(FOREIGN):
        number = section.removeprefix(FOREIGN)
        return f"Item {number}. {FOREIGN_NAMES[number]}"
    return f"Item {section}. {SECTION_NAMES[section]}" if section in SECTION_NAMES else "Cover and contents"
