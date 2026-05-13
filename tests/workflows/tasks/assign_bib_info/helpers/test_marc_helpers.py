from unittest.mock import AsyncMock

import pytest

from app.schemas.MARC.fields import (
    MARCDataField,
    MARCFieldCandidate,
    MARCFieldValue,
    MARCSubfield,
)
from app.schemas.MARC.records import ExistingMARCRecordDataField
from app.schemas.catalogues.authority import ResponsiblePerson, Role
from app.schemas.catalogues.anakon import AggregationItem, MatchingFieldItem
from app.schemas.domain.bibliography_extraction import (
    BibliographyRecord,
    PublishingGroup,
    PublishingInfo,
)
from app.schemas.workflow.context import WorkflowContext
from app.schemas.workflow.physical_description import PhysicalDescription
from app.schemas.workflow.provenance import Stage, Step, StepKind
from app.schemas.workflow.title_normalization import TitleNormalization
from app.MARC.country_code_f044.country_code import CountryCodeAssignment, CountryCodePlacesAssignment
from app.MARC.series_f490_830 import series as series_module
from app.MARC import helpers as marc_helpers_module
from app.MARC.assignment import assign as assignment_module
from app.MARC.cataloging_source_f040 import source as source_module
from app.MARC.content_media_carrier_f336_337_338 import types as types_module
from app.MARC.control_fields import control as control_module
from app.MARC.country_code_f044 import field as country_field_module
from app.MARC.edition_f250 import edition as edition_module
from app.MARC.language_f041_546 import language as language_module
from app.MARC.physical_description_f300 import physical as physical_module
from app.MARC.publication_f264 import publication as publication_module
from app.MARC.standard_identifiers_f020 import isbn as isbn_module
from app.MARC.title_f245 import title as title_module


def _person(name: str, lemmatized: str, roles: list[Role]) -> ResponsiblePerson:
    return ResponsiblePerson(name=name, lemmatized_name=lemmatized, roles=roles)


def _field(tag: str) -> MARCDataField:
    return MARCDataField(
        MARC_code=tag,
        repeatable=True,
        stage=Stage.DRAFT,
        candidates=[
            MARCFieldCandidate(
                provenance=[Step(kind=StepKind.ASSIGNMENT, description="x")],
                is_extracted=False,
                score=1.0,
                MARC_representation=MARCFieldValue(
                    subfields=[MARCSubfield(code="a", value="value")]
                ),
            )
        ],
    )


def test_assign_f003_control_number_identifier() -> None:
    field = control_module.assign_f003_control_number_identifier("CZ-TEST")
    assert field.MARC_code == "003"
    assert field.value == "CZ-TEST"
    assert field.stage == Stage.DRAFT


def test_assign_f005_current_date_time_shape() -> None:
    field = control_module.assign_f005_current_date_time()
    assert field.MARC_code == "005"
    assert len(field.value) == 16
    assert field.value[14] == "."


def test_create_isbn_field() -> None:
    field = isbn_module.create_isbn_field(" 9788020012345 ")
    assert field.MARC_code == "020"
    assert field.candidates[0].MARC_representation.subfields[0].value == "9788020012345"


def test_assign_f020_isbn_returns_none_without_isbn() -> None:
    assert isbn_module.assign_f020_isbn(connection=object(), isbn=None) is None


def test_assign_f020_isbn_returns_none_for_invalid_isbn(monkeypatch) -> None:
    monkeypatch.setattr(isbn_module, "validate_isbn", lambda conn, isbn: False)
    assert isbn_module.assign_f020_isbn(connection=object(), isbn="bad") is None


def test_assign_f020_isbn_returns_field_for_valid_isbn(monkeypatch) -> None:
    monkeypatch.setattr(isbn_module, "validate_isbn", lambda conn, isbn: True)
    field = isbn_module.assign_f020_isbn(connection=object(), isbn="9788020012345")
    assert field is not None
    assert field.MARC_code == "020"


@pytest.mark.asyncio
async def test_assign_f008_control_field_uses_country_code_assignment() -> None:
    country_codes_assignment = CountryCodePlacesAssignment(
        places_assignment=[CountryCodeAssignment(place="Praha", marc_code="xr ")]
    )

    extracted = BibliographyRecord(
        language="CZE",
        publishing_info=[
            PublishingInfo(
                groups=[PublishingGroup(places_of_publishing=["V Praze"])],
                year_of_publishing="2024",
            )
        ],
        illustrators=["Someone"],
    )
    field = await control_module.assign_f008_control_field(
        extracted_bib_data=extracted,
        country_codes_assignment=country_codes_assignment,
    )

    assert field.language == "cze"
    assert field.place_of_publication == "xr "
    assert field.date1 == "2024"
    assert field.illustrations == "a"


@pytest.mark.asyncio
async def test_assign_f008_control_field_uses_copyright_as_fallback_date() -> None:
    extracted = BibliographyRecord(
        publishing_info=[
            PublishingInfo(
                groups=[PublishingGroup(publisher_names=["Wilhelm Gottlieb Korn"])],
                copyright_date="©1935",
            )
        ],
    )

    field = await control_module.assign_f008_control_field(
        extracted_bib_data=extracted,
        country_codes_assignment=None,
    )

    assert field.date_type == "t"
    assert field.date1 == "1935"
    assert field.date2 == "1935"
    assert field.build_008_string()[6:15] == "t19351935"


@pytest.mark.asyncio
async def test_assign_f008_control_field_prefers_publication_date_over_copyright() -> None:
    extracted = BibliographyRecord(
        publishing_info=[
            PublishingInfo(
                groups=[PublishingGroup(publisher_names=["Nakladatel"])],
                year_of_publishing="1934",
                copyright_date="©1935",
            )
        ],
    )

    field = await control_module.assign_f008_control_field(
        extracted_bib_data=extracted,
        country_codes_assignment=None,
    )

    assert field.date_type == "s"
    assert field.date1 == "1934"
    assert field.date2 is None
    assert field.build_008_string()[6:15] == "s1934    "


def test_assign_f040_cataloging_source() -> None:
    field = source_module.assign_f040_cataloging_source(" BOA001 ")
    assert field is not None
    assert field.MARC_code == "040"
    values = [sub.value for sub in field.candidates[0].MARC_representation.subfields]
    assert values == ["BOA001", "cze", "rda"]


def test_assign_f041_language_returns_none_without_translated_from() -> None:
    assert language_module.assign_f041_language("cze", None) is None


def test_assign_f041_language_with_translation() -> None:
    field = language_module.assign_f041_language(" CZE ", " ENG ")
    assert field is not None
    assert field.MARC_code == "041"
    subfields = field.candidates[0].MARC_representation.subfields
    assert [(s.code, s.value) for s in subfields] == [("a", "cze"), ("h", "eng")]


@pytest.mark.asyncio
async def test_assign_f044_country_code_for_multiple_countries() -> None:
    field = await country_field_module.assign_f044_country_code(
        country_code_assignments=[
            CountryCodeAssignment(place="Praha", marc_code="xr "),
            CountryCodeAssignment(place="Paris", marc_code="fr "),
        ],
    )

    assert field is not None
    assert field.MARC_code == "044"
    subfield_values = {
        s.value for s in field.candidates[0].MARC_representation.subfields
    }
    assert subfield_values == {"xr ", "fr "}


@pytest.mark.asyncio
async def test_assign_f044_country_code_returns_none_for_single_country() -> None:
    field = await country_field_module.assign_f044_country_code(
        country_code_assignments=[CountryCodeAssignment(place="Praha", marc_code="xr ")],
    )

    assert field is None




def test_apply_f245_punctuation_rules() -> None:
    subfields = [
        MARCSubfield(code="a", value="The title"),
        MARCSubfield(code="b", value="subtitle"),
        MARCSubfield(code="c", value="author"),
    ]

    title_module._apply_f245_punctuation(subfields)

    assert [s.value for s in subfields] == ["The title :", "subtitle /", "author"]


def test_assign_f245_title_creates_field_with_indicators_and_subfields() -> None:
    field = title_module.assign_f245_title(
        title="The Title",
        subtitle="subtitle",
        authors_responsibility_statement=None,
        normalized_title_info=TitleNormalization(
            title="The normalized title",
            subtitle="Normalized subtitle",
            original_title="Original title",
            original_subtitle=None,
        ),
        responsible_persons=[_person("A", "Author", [Role.AUTHOR])],
        steps_title_normalization=[],
    )

    assert field is not None
    assert field.MARC_code == "245"
    marc_value = field.candidates[0].MARC_representation
    assert marc_value.ind1 == "1"
    assert marc_value.ind2 == "4"
    assert marc_value.subfields[0].code == "a"
    assert marc_value.subfields[1].code == "b"


def test_count_non_ordering_characters() -> None:
    assert marc_helpers_module.count_non_ordering_characters("The book") == "4"
    assert marc_helpers_module.count_non_ordering_characters("L'histoire") == "2"
    assert marc_helpers_module.count_non_ordering_characters("Kniha") == "0"


def test_assign_f250_edition() -> None:
    assert edition_module.assign_f250_edition(None, None) is None
    field = edition_module.assign_f250_edition(" 2. vydání ", " bearbeitet von Richard Schurig ")
    assert field is not None
    assert field.MARC_code == "250"
    assert field.candidates[0].MARC_representation.subfields[0].value == "2. vydání"
    assert field.candidates[0].MARC_representation.subfields[1].code == "b"
    assert field.candidates[0].MARC_representation.subfields[1].value == "bearbeitet von Richard Schurig"


def test_f264_publisher_steps_include_extraction_and_assignment_steps() -> None:
    steps = publication_module.f264_publisher_steps(
        PublishingInfo(
            groups=[
                PublishingGroup(
                    places_of_publishing=["Praha"],
                    publisher_names=["Nakladatele"],
                )
            ],
            year_of_publishing="2020",
        )
    )
    kinds = [s.kind for s in steps]
    assert StepKind.EXTRACTION in kinds
    assert StepKind.ASSIGNMENT in kinds


def test_assign_f264_publisher_returns_empty_list_when_all_inputs_missing() -> None:
    assert publication_module.assign_f264_publisher(
        publishing_info=[],
    ) == []


def test_assign_f264_publisher_returns_repeatable_fields() -> None:
    fields = publication_module.assign_f264_publisher(
        publishing_info=[
            PublishingInfo(
                groups=[PublishingGroup(places_of_publishing=["Praha"])],
                year_of_publishing="2020",
            ),
            PublishingInfo(
                groups=[PublishingGroup(places_of_publishing=["Brno"])],
                year_of_publishing="2021",
            ),
        ],
    )

    assert len(fields) == 2
    assert [
        [(s.code, s.value) for s in field.candidates[0].MARC_representation.subfields]
        for field in fields
    ] == [
        [("a", "Praha :"), ("c", "2020")],
        [("a", "Brno :"), ("c", "2021")],
    ]


def test_assign_f264_publisher_uses_extracted_publisher_text() -> None:
    fields = publication_module.assign_f264_publisher(
        publishing_info=[
            PublishingInfo(
                groups=[
                    PublishingGroup(
                        places_of_publishing=["Praha"],
                        publisher_names=["Nakladatele"],
                    )
                ],
                year_of_publishing="2020",
            )
        ],
    )

    assert len(fields) == 1
    field = fields[0]
    subfields = field.candidates[0].MARC_representation.subfields
    assert [(s.code, s.value) for s in subfields] == [
        ("a", "Praha :"),
        ("b", "Nakladatele,"),
        ("c", "2020"),
    ]


def test_assign_f264_publisher_adds_anakon_candidates_with_occurrence_scores(
    monkeypatch,
) -> None:
    def fake_anakon_search_matching_fields(**kwargs):
        assert kwargs["field"] == "264"
        assert kwargs["subfield_queries"] == [
            ("a", "Praha"),
            ("b", "Nakladatele"),
            ("c", "2020"),
        ]
        return (
            [
                MatchingFieldItem(
                    field=ExistingMARCRecordDataField(
                        tag="264",
                        ind1="",
                        ind2="1",
                        subfields=[
                            MARCSubfield(code="a", value="Praha :"),
                            MARCSubfield(code="b", value="Nakladatele,"),
                            MARCSubfield(code="c", value="2020"),
                        ],
                    ),
                    count=3,
                ),
                MatchingFieldItem(
                    field=ExistingMARCRecordDataField(
                        tag="264",
                        ind1="",
                        ind2="1",
                        subfields=[
                            MARCSubfield(code="a", value="Praha :"),
                            MARCSubfield(code="b", value="Nakladatelství,"),
                            MARCSubfield(code="c", value="2020"),
                        ],
                    ),
                    count=1,
                ),
            ],
            4,
        )

    monkeypatch.setattr(
        publication_module,
        "anakon_search_matching_fields",
        fake_anakon_search_matching_fields,
    )

    fields = publication_module.assign_f264_publisher(
        publishing_info=[
            PublishingInfo(
                groups=[
                    PublishingGroup(
                        places_of_publishing=["Praha"],
                        publisher_names=["Nakladatele"],
                    )
                ],
                year_of_publishing="2020",
            )
        ],
    )

    candidates = fields[0].candidates
    assert len(candidates) == 3
    assert candidates[0].is_extracted is True
    assert [candidate.score for candidate in candidates[1:]] == [0.75, 0.25]
    assert [
        candidate.scoring_features["anakon_occurrence_count"].value
        for candidate in candidates[1:]
    ] == [3, 1]


def test_assign_f264_publisher_groups_multiple_places_for_single_publisher(
) -> None:
    fields = publication_module.assign_f264_publisher(
        publishing_info=[
            PublishingInfo(
                groups=[
                    PublishingGroup(
                        places_of_publishing=["Kassel", "Praha"],
                        publisher_names=["Bärenreiter"],
                    )
                ],
                year_of_publishing="2001",
            )
        ],
    )

    subfields = fields[0].candidates[0].MARC_representation.subfields
    assert [(s.code, s.value) for s in subfields] == [
        ("a", "Kassel ;"),
        ("a", "Praha :"),
        ("b", "Bärenreiter,"),
        ("c", "2001"),
    ]


def test_assign_f264_publisher_groups_multiple_places_and_publishers() -> None:
    fields = publication_module.assign_f264_publisher(
        publishing_info=[
            PublishingInfo(
                groups=[
                    PublishingGroup(
                        places_of_publishing=["Bratislava"],
                        publisher_names=["Smena"],
                    ),
                    PublishingGroup(
                        places_of_publishing=["[Praha]"],
                        publisher_names=["Mladá fronta", "Naše vojsko"],
                    ),
                ],
                year_of_publishing="1988",
            )
        ],
    )

    subfields = fields[0].candidates[0].MARC_representation.subfields
    assert [(s.code, s.value) for s in subfields] == [
        ("a", "Bratislava :"),
        ("b", "Smena ;"),
        ("a", "[Praha] :"),
        ("b", "Mladá fronta :"),
        ("b", "Naše vojsko,"),
        ("c", "1988"),
    ]


def test_assign_f264_publisher_uses_copyright_when_publication_date_missing() -> None:
    fields = publication_module.assign_f264_publisher(
        publishing_info=[
            PublishingInfo(
                copyright_date="Copyright 1935",
            )
        ],
    )

    assert len(fields) == 2
    assert [
        (
            field.candidates[0].MARC_representation.ind2,
            [(s.code, s.value) for s in field.candidates[0].MARC_representation.subfields],
        )
        for field in fields
    ] == [
        ("1", [("c", "[1935]")]),
        ("4", [("c", "©1935")]),
    ]


def test_assign_f264_publisher_keeps_verlag_as_publisher_with_copyright_fallback() -> None:
    fields = publication_module.assign_f264_publisher(
        publishing_info=[
            PublishingInfo(
                groups=[
                    PublishingGroup(
                        places_of_publishing=["Breslau"],
                        publisher_names=["Wilh. Gottl. Korn Verlag"],
                        is_manufacturer=True,
                    )
                ],
                copyright_date="Copyright 1935",
            )
        ],
    )

    assert len(fields) == 2
    assert [
        (
            field.candidates[0].MARC_representation.ind2,
            [
                (s.code, s.value)
                for s in field.candidates[0].MARC_representation.subfields
            ],
        )
        for field in fields
    ] == [
        (
            "1",
            [
                ("a", "Breslau :"),
                ("b", "Wilh. Gottl. Korn Verlag,"),
                ("c", "[1935]"),
            ],
        ),
        ("4", [("c", "©1935")]),
    ]


def test_assign_f264_publisher_omits_copyright_when_publication_date_present() -> None:
    fields = publication_module.assign_f264_publisher(
        publishing_info=[
            PublishingInfo(
                groups=[PublishingGroup(publisher_names=["Nakladatel"])],
                year_of_publishing="1934",
                copyright_date="©1935",
            )
        ],
    )

    assert len(fields) == 1
    field = fields[0]
    assert field.candidates[0].MARC_representation.ind2 == "1"
    assert [(s.code, s.value) for s in field.candidates[0].MARC_representation.subfields] == [
        ("b", "Nakladatel,"),
        ("c", "1934"),
    ]


@pytest.mark.asyncio
async def test_assign_f300_physical_description_assigns_subfields_and_warnings() -> (
    None
):
    book_service = AsyncMock()
    physical = PhysicalDescription(
        last_page_number_arabic=120,
        last_page_number_roman="VII",
        height=20.1,
        width=14.0,
    )

    field = await physical_module.assign_f300_physical_description(
        physical_description=physical,
        page_types=[],
        illustrated=True,
        book_service=book_service,
        book_id=99,
    )

    assert field is not None
    subfields = field.candidates[0].MARC_representation.subfields
    assert [(s.code, s.value) for s in subfields] == [
        ("a", "VII, 120 stran :"),
        ("b", "ilustrace ;"),
        ("c", "21 cm"),
    ]
    book_service.add_book_warning.assert_not_awaited()


@pytest.mark.asyncio
async def test_assign_f300_physical_description_adds_warnings_when_values_missing() -> (
    None
):
    book_service = AsyncMock()
    physical = PhysicalDescription(
        last_page_number_arabic=None,
        last_page_number_roman=None,
        height=None,
        width=14.0,
    )

    field = await physical_module.assign_f300_physical_description(
        physical_description=physical,
        page_types=[],
        illustrated=False,
        book_service=book_service,
        book_id=99,
    )

    assert field is None
    assert book_service.add_book_warning.await_count == 2


def test_assign_f336_f337_f338_defaults() -> None:
    assert types_module.assign_f336_content_type().MARC_code == "336"
    assert types_module.assign_f337_media_type().MARC_code == "337"
    assert types_module.assign_f338_carrier_type().MARC_code == "338"


def test_assign_series_builds_f490_and_f830(monkeypatch) -> None:
    monkeypatch.setattr(
        series_module, "normalize_series_name_llm", lambda s, c, m: "Edice X"
    )
    monkeypatch.setattr(
        series_module,
        "aggregate_series_info",
        lambda series_query, field: (
            ([AggregationItem(value="Edice X;", count=2)], 2)
            if field == "830"
            else ([AggregationItem(value="Edice X", count=1)], 1)
        ),
    )

    f490, f830 = series_module.assign_series(
        "Edice X.", "12", llm_client=object(), text_model="model"
    )

    assert f490 is not None
    assert f490.MARC_code == "490"
    assert f490.candidates[0].MARC_representation.ind1 == "1"
    assert [
        (s.code, s.value) for s in f490.candidates[0].MARC_representation.subfields
    ] == [("a", "Edice X ;"), ("v", "12")]

    assert f830 is not None
    assert f830.MARC_code == "830"
    assert [(s.code, s.value) for s in f830.candidates[0].MARC_representation.subfields] == [
        ("a", "Edice X"),
    ]

    assert series_module.assign_series(None, None, llm_client=object(), text_model="model") == (
        None,
        None,
    )


def test_is_role_present() -> None:
    people = [_person("A", "A", [Role.AUTHOR])]
    assert assignment_module.is_role_present(people, Role.AUTHOR) is True
    assert assignment_module.is_role_present(people, Role.EDITOR) is False


def test_normalize_title_updates_workflow_context(monkeypatch) -> None:
    monkeypatch.setattr(
        assignment_module,
        "normalize_title_llm",
        lambda title, subtitle, original_title, original_subtitle, llm_client, model, language_hint: TitleNormalization(
            title="Normalized",
            subtitle="Subtitle normalized",
            original_title=original_title,
            original_subtitle=original_subtitle,
        ),
    )
    workflow_ctx = WorkflowContext(
        book_id=10,
        raw_extracted_bibliography=BibliographyRecord(
            title="Original",
            subtitle="Sub",
            language="cs",
        ),
    )

    steps = assignment_module.normalize_title(
        workflow_ctx, llm_client=object(), text_model="text-model"
    )

    assert len(steps) == 2
    assert workflow_ctx.normalized_title_info is not None
    assert workflow_ctx.normalized_title_info.title == "Normalized"
    assert workflow_ctx.normalized_title_info.subtitle == "Subtitle normalized"
