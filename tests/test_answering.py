from disclosure import answering


def test_a_reply_with_extra_text_can_be_read():
    content = [{"type": "reasoning", "summary": []}, {"type": "text", "text": 'Here: {"found": false} done'}]
    assert answering.read_answer({"choices": [{"message": {"content": content}}]}) == {"found": False}
    assert answering.read_answer({"choices": [{"message": {"content": "no"}}]}) is None


def test_a_passage_found_twice_comes_first():
    sections = {"a": "1", "b": "8", "c": "1"}
    assert answering.join_rankings([["a", "b"], ["c", "b"]], sections)[0] == "b"
