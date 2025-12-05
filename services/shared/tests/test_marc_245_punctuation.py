import pytest
from shared.models.marc.fields import MarcSubfield
from shared.workflows.tasks.assign_bib_info.helpers.marc_helpers import (
    _apply_f245_punctuation,
)


class TestMarc245Punctuation:
    def test_title_with_subtitle(self):
        """Test: Title : subtitle"""
        subfields = [
            MarcSubfield(code="a", value="Medvídek Pú"),
            MarcSubfield(code="b", value="příběh"),
        ]
        _apply_f245_punctuation(subfields)

        assert subfields[0].value == "Medvídek Pú :"
        assert subfields[1].value == "příběh"

    def test_title_with_subtitle_and_responsibility(self):
        subfields = [
            MarcSubfield(code="a", value="Židovské památky Moravy a Slezska"),
            MarcSubfield(code="b", value="Jewish monuments of Moravia and Silesia"),
            MarcSubfield(code="c", value="Jaroslav Klenovský"),
        ]
        _apply_f245_punctuation(subfields)

        assert subfields[0].value == "Židovské památky Moravy a Slezska :"
        assert subfields[1].value == "Jewish monuments of Moravia and Silesia /"
        assert subfields[2].value == "Jaroslav Klenovský"

    def test_title_with_parallel_title(self):
        """Test: Title : subtitle = Parallel title (combined in single $b)"""
        subfields = [
            MarcSubfield(code="a", value="Císař"),
            MarcSubfield(code="b", value="život a dílo = Der Kaiser"),
        ]
        _apply_f245_punctuation(subfields)

        assert subfields[0].value == "Císař :"
        assert subfields[1].value == "život a dílo = Der Kaiser"

    def test_title_with_parallel_title_and_responsibility(self):
        """Test: Title : subtitle = Parallel / responsibility (single $b)"""
        subfields = [
            MarcSubfield(code="a", value="Císař"),
            MarcSubfield(code="b", value="život a dílo = Der Kaiser"),
            MarcSubfield(code="c", value="sepsal Jan Novák"),
        ]
        _apply_f245_punctuation(subfields)

        assert subfields[0].value == "Císař :"
        assert subfields[1].value == "život a dílo = Der Kaiser /"
        assert subfields[2].value == "sepsal Jan Novák"

    def test_title_with_responsibility_only(self):
        """Test: Title / responsibility"""
        subfields = [
            MarcSubfield(code="a", value="Bratr spánku"),
            MarcSubfield(code="c", value="Robert Schneider ; přeložil Evžen Turnovský"),
        ]
        _apply_f245_punctuation(subfields)

        assert subfields[0].value == "Bratr spánku /"
        assert subfields[1].value == "Robert Schneider ; přeložil Evžen Turnovský"

    def test_title_with_part_number_and_name(self):
        """Test: Title. Part number, Part name"""
        subfields = [
            MarcSubfield(code="a", value="Dějepis pro gymnázia a střední školy"),
            MarcSubfield(code="n", value="4"),
            MarcSubfield(code="p", value="Nejnovější dějiny"),
        ]
        _apply_f245_punctuation(subfields)

        assert subfields[0].value == "Dějepis pro gymnázia a střední školy."
        assert subfields[1].value == "4,"
        assert subfields[2].value == "Nejnovější dějiny"

    def test_title_with_part_and_responsibility(self):
        """Test: Title. Part number, Part name / responsibility"""
        subfields = [
            MarcSubfield(code="a", value="Dějepis pro gymnázia a střední školy"),
            MarcSubfield(code="n", value="4"),
            MarcSubfield(code="p", value="Nejnovější dějiny"),
            MarcSubfield(code="c", value="J.J. Kuklík"),
        ]
        _apply_f245_punctuation(subfields)

        assert subfields[0].value == "Dějepis pro gymnázia a střední školy."
        assert subfields[1].value == "4,"
        assert subfields[2].value == "Nejnovější dějiny /"
        assert subfields[3].value == "J.J. Kuklík"

    def test_hierarchical_parts(self):
        """Test: Title. Part, Subpart. Subsubpart"""
        subfields = [
            MarcSubfield(code="a", value="Vlastivěda moravská"),
            MarcSubfield(code="n", value="II"),
            MarcSubfield(code="p", value="Místopis"),
            MarcSubfield(code="p", value="Kroměřížský okres"),
        ]
        _apply_f245_punctuation(subfields)

        assert subfields[0].value == "Vlastivěda moravská."
        assert subfields[1].value == "II,"
        assert subfields[2].value == "Místopis."
        assert subfields[3].value == "Kroměřížský okres"

    def test_title_only(self):
        """Test: Title (no punctuation at end)"""
        subfields = [
            MarcSubfield(code="a", value="Kniha o Redutě"),
        ]
        _apply_f245_punctuation(subfields)

        assert subfields[0].value == "Kniha o Redutě"

    def test_alternative_title(self):
        """Test: Title, aneb, Alternative title / responsibility"""
        subfields = [
            MarcSubfield(
                code="a", value="Hadi v oblecích, aneb, Psychopat jde do práce"
            ),
            MarcSubfield(
                code="c",
                value="Paul Babiak, Robert D. Hare ; z anglického originálu Snakes in suits přeložila Zuzana Gabajová",
            ),
        ]
        _apply_f245_punctuation(subfields)

        assert subfields[0].value == "Hadi v oblecích, aneb, Psychopat jde do práce /"
        assert (
            subfields[1].value
            == "Paul Babiak, Robert D. Hare ; z anglického originálu Snakes in suits přeložila Zuzana Gabajová"
        )

    def test_removes_existing_punctuation(self):
        """Test that existing punctuation is properly replaced"""
        subfields = [
            MarcSubfield(code="a", value="Medvídek Pú."),
            MarcSubfield(code="b", value="příběh:"),
            MarcSubfield(code="c", value="autor"),
        ]
        _apply_f245_punctuation(subfields)

        assert subfields[0].value == "Medvídek Pú :"
        assert subfields[1].value == "příběh /"
        assert subfields[2].value == "autor"

    def test_complex_example_with_all_elements(self):
        """Test complex example: Title : subtitle = Parallel. Part, Part name / responsibility (single $b)"""
        subfields = [
            MarcSubfield(code="a", value="Cestami krajánků, aneb, Putování po mlýnech"),
            MarcSubfield(
                code="b",
                value="levostranné přítoky Mže = Auf der Wegen der Mühlgehilfen",
            ),
            MarcSubfield(code="n", value="Díl II"),
            MarcSubfield(code="p", value="Linksseitige Zuflüsse"),
            MarcSubfield(code="c", value="Zdeněk Procházka ; překlad: Miroslav Vetrák"),
        ]
        _apply_f245_punctuation(subfields)

        assert subfields[0].value == "Cestami krajánků, aneb, Putování po mlýnech :"
        assert (
            subfields[1].value
            == "levostranné přítoky Mže = Auf der Wegen der Mühlgehilfen."
        )
        assert subfields[2].value == "Díl II,"
        assert subfields[3].value == "Linksseitige Zuflüsse /"
        assert subfields[4].value == "Zdeněk Procházka ; překlad: Miroslav Vetrák"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
