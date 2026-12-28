import hashlib
import time
from datetime import date

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from disclosure import settings

SCHEMA = pa.schema([("id", pa.string()), ("text_hash", pa.string()), ("vector", pa.list_(pa.float32()))])


class LocalModel:
    def __init__(self):
        from fastembed import TextEmbedding

        self.model = TextEmbedding(
            settings.EMBEDDING_MODEL,
            cache_dir=str(settings.MODELS),
            threads=settings.EMBEDDING_THREADS,
            providers=["CPUExecutionProvider"],
        )

    def embed(self, texts):
        return list(self.model.embed(texts, batch_size=settings.TEXTS_PER_BATCH))


def with_context(passage, company):
    year_end = date.fromisoformat(company["period_end"])
    return (
        f"{company['name']}, annual report for the fiscal year ended {year_end:%B} {year_end.day}, {year_end.year}. "
        f"{passage['section_title']}\n{passage['text']}"
    )


def normalise(vector):
    vector = np.asarray(vector, dtype=np.float32)
    length = np.linalg.norm(vector)
    if not np.isfinite(length) or length == 0:
        raise ValueError("The model returned a vector that cannot be used")
    return vector / length


def save(rows, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".part")
    pq.write_table(pa.Table.from_pylist(rows, SCHEMA), temporary)
    temporary.replace(path)


def embed_rows(model, name, rows):
    for row in rows:
        row["text_hash"] = hashlib.sha256(f"{settings.EMBEDDING_MODEL}\n{row['text']}".encode()).hexdigest()
    folder = settings.VECTORS / name
    wanted = {(row["id"], row["text_hash"]) for row in rows}
    parts = sorted(folder.glob("*.parquet"))
    done = set()
    for part in parts:
        table = pq.read_table(part, columns=["id", "text_hash"])
        done.update(zip(table["id"].to_pylist(), table["text_hash"].to_pylist()))
    missing = [row for row in rows if (row["id"], row["text_hash"]) not in done]
    print(f"{name}: {len(rows) - len(missing):,} of {len(rows):,} are already there.", flush=True)
    number = int(parts[-1].stem) if parts else 0
    missing.sort(key=lambda row: len(row["text"]), reverse=True)
    begin, ready = time.monotonic(), 0
    for start in range(0, len(missing), settings.TEXTS_PER_SAVE):
        group = missing[start : start + settings.TEXTS_PER_SAVE]
        vectors = model.embed([row["text"] for row in group])
        found = [
            {"id": row["id"], "text_hash": row["text_hash"], "vector": normalise(vector)}
            for row, vector in zip(group, vectors, strict=True)
        ]
        number += 1
        save(found, folder / f"{number:05}.parquet")
        ready += len(found)
        speed = ready / max(time.monotonic() - begin, 0.001) * 60
        left = (len(missing) - ready) / speed
        print(f"{ready:,} of {len(missing):,} done, {speed:,.0f} per minute, about {left:.0f} minutes left", flush=True)
    return collect(folder, wanted, settings.READY / f"{name}_vectors.parquet")


def collect(folder, wanted, target):
    seen, sizes = set(), set()
    temporary = target.with_name(target.name + ".part")
    with pq.ParquetWriter(temporary, SCHEMA) as writer:
        for part in sorted(folder.glob("*.parquet")):
            table = pq.read_table(part)
            keep = []
            for key in zip(table["id"].to_pylist(), table["text_hash"].to_pylist()):
                keep.append(key in wanted and key not in seen)
                seen.add(key)
            table = table.filter(pa.array(keep, pa.bool_()))
            sizes.update(table["vector"].combine_chunks().value_lengths().unique().to_pylist())
            writer.write_table(table)
    if not wanted <= seen or len(sizes) != 1:
        raise SystemExit("Some vectors are missing or have a different length. Run the same command again.")
    temporary.replace(target)
    return {"texts": len(wanted), "numbers_per_text": sizes.pop()}


def embed(model, file_prefix=""):
    def read(name):
        path = settings.READY / f"{file_prefix}{name}.parquet"
        if not path.exists():
            raise SystemExit("The passages are missing. Run the prepare step first.")
        return pq.read_table(path).to_pylist()

    companies = {company["ticker"]: company for company in read("companies")}
    questions = [{"id": row["question_id"], "text": settings.QUERY_PREFIX + row["question"]} for row in read("questions")]
    passages = [
        {"id": row["chunk_id"], "text": settings.PASSAGE_PREFIX + with_context(row, companies[row["ticker"]])} for row in read("passages")
    ]
    result = {
        "questions": embed_rows(model, f"{file_prefix}question", questions),
        "passages": embed_rows(model, f"{file_prefix}passage", passages),
    }
    for name, numbers in result.items():
        print(f"{name}: {numbers['texts']:,} texts with {numbers['numbers_per_text']:,} numbers each")
    print("Finished.")
    return result
