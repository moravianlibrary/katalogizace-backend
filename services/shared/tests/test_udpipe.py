import pytest
from unittest.mock import patch
from shared.workflows.helpers.udpipe import extract_names_from_string


def create_conllu_line(id, form, lemma, upos, feats=""):
    """Helper to create a CONLLU line for mocking UDPipe response."""
    # ID, FORM, LEMMA, UPOS, XPOS, FEATS, HEAD, DEPREL, DEPS, MISC
    return f"{id}\t{form}\t{lemma}\t{upos}\t_\t{feats}\t0\troot\t_\t_"


@pytest.mark.parametrize(
    "input_text, mock_response_lines, expected_names",
    [
        # 1. Simple Name
        (
            "Josef Lada",
            [
                create_conllu_line("1", "Josef", "Josef", "PROPN"),
                create_conllu_line("2", "Lada", "Lada", "PROPN"),
            ],
            ["Josef Lada"],
        ),
        # 2. Name with Preposition (Noble name) - "z" is in allowed_adps
        (
            "Jan Roháč z Dubé",
            [
                create_conllu_line("1", "Jan", "Jan", "PROPN"),
                create_conllu_line("2", "Roháč", "Roháč", "PROPN"),
                create_conllu_line("3", "z", "z", "ADP"),
                create_conllu_line("4", "Dubé", "Dubá", "PROPN", "NameType=Geo"),
            ],
            ["Jan Roháč z Dubé"],  # Dubé is Geo, so form is used
        ),
        # 3. German Name with "von"
        (
            "Johann Wolfgang von Goethe",
            [
                create_conllu_line("1", "Johann", "Johann", "PROPN"),
                create_conllu_line("2", "Wolfgang", "Wolfgang", "PROPN"),
                create_conllu_line("3", "von", "von", "ADP"),
                create_conllu_line("4", "Goethe", "Goethe", "PROPN"),
            ],
            ["Johann Wolfgang von Goethe"],
        ),
        # 4. Dutch/German Name with "van"
        (
            "Ludwig van Beethoven",
            [
                create_conllu_line("1", "Ludwig", "Ludwig", "PROPN"),
                create_conllu_line("2", "van", "van", "ADP"),
                create_conllu_line("3", "Beethoven", "Beethoven", "PROPN"),
            ],
            ["Ludwig van Beethoven"],
        ),
        # 5. French Name with "de"
        (
            "Honoré de Balzac",
            [
                create_conllu_line("1", "Honoré", "Honoré", "PROPN"),
                create_conllu_line("2", "de", "de", "ADP"),
                create_conllu_line("3", "Balzac", "Balzac", "PROPN"),
            ],
            ["Honoré de Balzac"],
        ),
        # 6. Input with noise (preposition "s" - NOT in allowed_adps)
        (
            "s ilustracemi Josefa Lady",
            [
                create_conllu_line("1", "s", "s", "ADP"),
                create_conllu_line("2", "ilustracemi", "ilustrace", "NOUN"),
                create_conllu_line("3", "Josefa", "Josef", "PROPN"),
                create_conllu_line("4", "Lady", "Lada", "PROPN"),
            ],
            ["Josef Lada"],
        ),
        # 7. Input with participle adjective (should be skipped)
        (
            "Illustrováno Jindřiškou Svěcenou",
            [
                create_conllu_line(
                    "1", "Illustrováno", "illustrovaný", "ADJ", "VerbForm=Part"
                ),
                create_conllu_line("2", "Jindřiškou", "Jindřiška", "PROPN"),
                create_conllu_line("3", "Svěcenou", "Svěcená", "PROPN"),
            ],
            ["Jindřiška Svěcená"],
        ),
        # 8. Coordinated names (should be split)
        (
            "Karel Čapek a Josef Čapek",
            [
                create_conllu_line("1", "Karel", "Karel", "PROPN"),
                create_conllu_line("2", "Čapek", "Čapek", "PROPN"),
                create_conllu_line("3", "a", "a", "CCONJ"),
                create_conllu_line("4", "Josef", "Josef", "PROPN"),
                create_conllu_line("5", "Čapek", "Čapek", "PROPN"),
            ],
            ["Karel Čapek", "Josef Čapek"],
        ),
        # 9. Name with "Geo" type but no preposition (just to test Geo logic)
        (
            "Kryštof Harant",
            [
                create_conllu_line("1", "Kryštof", "Kryštof", "PROPN"),
                create_conllu_line("2", "Harant", "Harant", "PROPN"),
            ],
            ["Kryštof Harant"],
        ),
    ],
)
def test_extract_names_from_string(input_text, mock_response_lines, expected_names):
    # Mock the response from UDPipe
    mock_response = {"result": "\n".join(mock_response_lines)}

    # We mock perform_request because process calls it
    with patch("shared.workflows.helpers.udpipe.perform_request") as mock_perform:
        mock_perform.return_value = mock_response

        names = extract_names_from_string(input_text, "http://mock-url")
        assert names == expected_names
