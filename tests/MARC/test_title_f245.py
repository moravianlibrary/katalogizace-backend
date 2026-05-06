from app.MARC.title_f245.title import _compact_initial_spaces



def test_compacts_two_initials():
    assert _compact_initial_spaces("Von F. C. Schubert") == "Von F.C. Schubert"


def test_compacts_three_initials():
    assert _compact_initial_spaces("J. R. R. Tolkien") == "J.R.R. Tolkien"


def test_leaves_single_initial_unchanged():
    assert _compact_initial_spaces("John F. Kennedy") == "John F. Kennedy"


def test_leaves_normal_words_unchanged():
    assert _compact_initial_spaces("Von Franz Carl Schubert") == "Von Franz Carl Schubert"


def test_handles_multiple_names_in_one_string():
    text = "Von F.  C. Schubert and J. R. R. Tolkien"
    assert _compact_initial_spaces(text) == "Von F.C. Schubert and J.R.R. Tolkien"


def test_preserves_space_after_final_initial_group():
    assert _compact_initial_spaces("F. C. Schubert") == "F.C. Schubert"
