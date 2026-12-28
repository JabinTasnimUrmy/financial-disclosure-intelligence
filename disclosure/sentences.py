import re

from disclosure.report import ReportReader, mark_sections

SECTIONS = ("1", "1A", "1C", "3")
SHORT_FORMS = re.compile(
    r"\b(?:U\.S|U\.K|E\.U|Inc|Corp|Co|Ltd|No|Nos|vs|Mr|Ms|Dr|St|e\.g|i\.e|etc|Jr|Sr|approx|Art|Sec|D\.C|N\.A|L\.P|[A-Z])\.$"
)
END = re.compile(r"(?<=[.!?;:])[”\"')\]]*\s+(?=[“\"'(]?[A-Z0-9•])")
NOISE = re.compile(
    r"^(risk factors.*\| ?\d+|table of contents|\d+|item \d+[a-c]?\.?.*|part i+v?|.{0,40}form 10-k.{0,40}|.{0,30}annual report.{0,20})$", re.IGNORECASE
)
RISKS = re.compile(r"^(?:item 1a\W*)?risk factors?(?: and other key information)?(?:\W*$|\. The following)", re.IGNORECASE)
AFTER_RISKS = re.compile(
    r"^(sustainability.*|human capital.*|managing global risk|information about our executive officers|cybersecurity|"
    r"governance|legal proceedings|properties|unresolved staff comments|market for .*stock|seasonal trends|"
    r"quantitative and qualitative.*|(consolidated )?statements? of .*|management.s discussion.*|management and auditor.*|report of independent.*)$", re.IGNORECASE,
)
MOST_RISK_LETTERS = 200_000
WORD = re.compile(r"[A-Za-z0-9][A-Za-z0-9'’&/-]*")


def split_sentences(text):
    parts, start = [], 0
    for border in END.finditer(text):
        piece = text[start : border.start()].strip()
        if text[border.start() - 1] in ";:" or SHORT_FORMS.search(piece):
            continue
        parts.append(text[start : border.end()].strip())
        start = border.end()
    parts.append(text[start:].strip())
    return [part for part in parts if part]


def join_paragraphs(blocks):
    joined = []
    for block in blocks:
        text = block["text"].strip()
        if block["kind"] == "table" or not text or NOISE.match(text):
            continue
        last = joined[-1] if joined else None
        if last and last["section"] == block["section"] and last["text"][-1] not in ".!?:;”\"" and text[0].islower():
            last["text"] += " " + text
        else:
            joined.append({"section": block["section"], "text": text})
    return joined


def mark_risks(blocks):
    for start, block in enumerate(blocks):
        if not RISKS.match(block["text"].strip()):
            continue
        end, letters = start + 1, 0
        while end < len(blocks) and letters < MOST_RISK_LETTERS and not AFTER_RISKS.match(blocks[end]["text"].strip()):
            letters += len(blocks[end]["text"])
            end += 1
        if letters > 15_000:
            for inside in blocks[start:end]:
                inside["section"] = "1A"
            return blocks
    return blocks


def read_sentences(content):
    blocks = mark_sections(ReportReader(content).read(), "10-K")
    if "1A" not in {block["section"] for block in blocks}:
        blocks = mark_risks(blocks)
    sections = {block["section"] for block in blocks}
    wanted = SECTIONS if "1A" in sections else (*SECTIONS, "Front")
    rows = []
    for number, paragraph in enumerate(join_paragraphs([block for block in blocks if block["section"] in wanted])):
        for sentence in split_sentences(re.sub(r"\s+", " ", paragraph["text"])):
            sentence = sentence.lstrip("•·▪◦*–- ")
            if len(WORD.findall(sentence)) >= 3:
                rows.append({"section": paragraph["section"], "paragraph": number, "text": sentence})
    return rows
