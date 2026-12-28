from disclosure.report import section_title

TARGET_LETTERS = 1800
MAX_LETTERS = 2600
HEADER_ROWS = 2


def split_text(text, size=MAX_LETTERS):
    pieces, piece = [], ""
    for sentence in text.replace(". ", ".\n").split("\n"):
        while len(sentence) > size:
            pieces.append((piece + " " + sentence[:size]).strip()[:size])
            piece, sentence = "", sentence[size:]
        if len(piece) + len(sentence) > size:
            pieces.append(piece.strip())
            piece = ""
        piece += " " + sentence
    return [part for part in [*pieces, piece.strip()] if part]


def table_parts(block, caption):
    rows, facts = block["rows"], block["row_facts"]
    header_size = 0
    while header_size < min(HEADER_ROWS, len(rows)) and not facts[header_size]:
        header_size += 1
    header = ([caption] if caption else []) + rows[:header_size]
    lines, found = list(header), []
    for row, row_facts in zip(rows[header_size:], facts[header_size:]):
        if sum(map(len, lines)) + len(row) > MAX_LETTERS and len(lines) > len(header):
            yield "\n".join(lines), found
            lines, found = list(header), []
        lines.append(row[:MAX_LETTERS])
        found = found + row_facts
    yield "\n".join(lines), found


def make_chunks(blocks, about):
    chunks = []
    texts, facts, section = [], [], None

    def close():
        nonlocal texts, facts
        if texts:
            number = len(chunks) + 1
            chunks.append(
                {
                    "chunk_id": f"{about['ticker']}-{about['period_end'][:4]}-{number:04}",
                    "ticker": about["ticker"],
                    "section": section,
                    "section_title": section_title(section),
                    "position": number,
                    "text": "\n".join(texts),
                    "facts": facts,
                }
            )
        texts, facts = [], []

    for block in blocks:
        if block["section"] != section:
            close()
            section = block["section"]
        if block["kind"] == "table" and len(block["rows"]) > 1:
            caption = texts[-1] if texts and len(texts[-1]) < 250 else ""
            close()
            for text, found in table_parts(block, caption):
                texts, facts = [text], found
                close()
            continue
        for piece in split_text(block["text"]):
            if texts and sum(map(len, texts)) + len(piece) > TARGET_LETTERS:
                close()
            texts.append(piece)
        facts = facts + block["facts"]
    close()
    return chunks
