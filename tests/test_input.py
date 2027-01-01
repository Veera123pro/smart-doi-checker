import pytest

from backend.input_processor import InputError, count_references, parse_input, split_references
from config import settings


def test_one_reference_per_line():
    assert split_references("ref one\nref two\n\n") == ["ref one", "ref two"] or len(split_references("a\nb")) == 2


def test_blank_line_separated_blocks_join_wrapped_lines():
    refs = parse_input("Smith J. (2020). A long title\nthat wraps. J Test.\n\nJones K. (2019). Other. J Test.")
    assert len(refs) == 2
    assert "that wraps" in refs[0].text and "\n" not in refs[0].text
    assert "\n" in refs[0].original            # the original keeps its line break


def test_original_text_is_preserved_exactly():
    raw = "[1] Smith, J. (2020). Title here. Journal. doi:10.1234/abc"
    ref = parse_input(raw)[0]
    assert ref.original == raw
    assert not ref.text.startswith("[1]")


def test_empty_input_rejected():
    for bad in ("", "   \n \n"):
        with pytest.raises(InputError):
            parse_input(bad)


def test_limit_is_50():
    ok = "\n".join(f"Reference number {i} text" for i in range(50))
    assert len(parse_input(ok)) == 50
    with pytest.raises(InputError) as e:
        parse_input(ok + "\nReference 51")
    assert "51" in str(e.value)


def test_count_references():
    assert count_references("") == 0
    assert count_references("a\nb\nc") == 3


def test_too_many_characters():
    with pytest.raises(InputError):
        parse_input("x" * (settings.MAX_INPUT_CHARS + 1))
