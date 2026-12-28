from disclosure.answering import join_rankings

PASSAGES_PER_CLAIM = 5


def choose_passages(by_words, by_meaning):
    found = {row["chunk_id"]: row for row in by_words + by_meaning}
    order = join_rankings(
        [[row["chunk_id"] for row in rows] for rows in (by_words, by_meaning)], dict.fromkeys(found, ""), audited_weight=0
    )
    return [found[chunk] for chunk in order[:PASSAGES_PER_CLAIM]]
