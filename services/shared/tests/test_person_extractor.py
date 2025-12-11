"""
Tests for the person_extractor module.
"""

import pytest
from shared.models.MARC.records import (
    ExistingMARCRecord,
    ExistingMARCRecordNormalField,
    ExistingMARCRecordSpecialField,
)
from shared.models.MARC.fields import MARCSubfield
from shared.workflows.tasks.query_catalogues.extract_person_info import (
    extract_person_info,
    get_special_field,
    get_normal_fields,
    get_subfield_values,
    extract_year_from_string,
    extract_identity_fields,
    extract_name_field,
    extract_dates,
)


@pytest.fixture
def sample_person_record():
    """Create a sample MARC authority record for testing."""
    return ExistingMARCRecord(
        record_id="jn19990001747",
        leader="01420cz  a2200373n  4500",
        special_fields=[
            ExistingMARCRecordSpecialField(tag="001", value="jn19990001747"),
            ExistingMARCRecordSpecialField(tag="003", value="CZ PrNK"),
        ],
        normal_fields=[
            ExistingMARCRecordNormalField(
                tag="046",
                ind1=" ",
                ind2=" ",
                subfields=[
                    MARCSubfield(code="f", value="1812"),
                    MARCSubfield(code="g", value="1870"),
                ],
            ),
            ExistingMARCRecordNormalField(
                tag="100",
                ind1="1",
                ind2=" ",
                subfields=[
                    MARCSubfield(code="a", value="Dickens, Charles,"),
                    MARCSubfield(code="d", value="1812-1870"),
                    MARCSubfield(code="7", value="jn19990001747"),
                ],
            ),
            ExistingMARCRecordNormalField(
                tag="370",
                ind1=" ",
                ind2=" ",
                subfields=[
                    MARCSubfield(code="a", value="Portsmouth"),
                    MARCSubfield(code="c", value="England"),
                ],
            ),
            ExistingMARCRecordNormalField(
                tag="374",
                ind1=" ",
                ind2=" ",
                subfields=[
                    MARCSubfield(code="a", value="novelist"),
                ],
            ),
            ExistingMARCRecordNormalField(
                tag="375",
                ind1=" ",
                ind2=" ",
                subfields=[
                    MARCSubfield(code="a", value="male"),
                ],
            ),
            ExistingMARCRecordNormalField(
                tag="678",
                ind1=" ",
                ind2=" ",
                subfields=[
                    MARCSubfield(
                        code="a",
                        value="English novelist, regarded as one of the greatest writers of the Victorian era.",
                    ),
                ],
            ),
        ],
    )


def test_get_special_field(sample_person_record):
    """Test retrieving special control fields."""
    assert get_special_field(sample_person_record, "001") == "jn19990001747"
    assert get_special_field(sample_person_record, "003") == "CZ PrNK"
    assert get_special_field(sample_person_record, "999") is None


def test_get_normal_fields(sample_person_record):
    """Test retrieving normal data fields."""
    fields_100 = get_normal_fields(sample_person_record, "100")
    assert len(fields_100) == 1
    assert fields_100[0].tag == "100"

    fields_999 = get_normal_fields(sample_person_record, "999")
    assert len(fields_999) == 0


def test_get_subfield_values(sample_person_record):
    """Test retrieving subfield values."""
    fields_100 = get_normal_fields(sample_person_record, "100")
    values_a = get_subfield_values(fields_100[0], "a")
    assert values_a == ["Dickens, Charles,"]

    values_d = get_subfield_values(fields_100[0], "d")
    assert values_d == ["1812-1870"]

    values_z = get_subfield_values(fields_100[0], "z")
    assert values_z == []


def test_extract_year_from_string():
    """Test year extraction from strings."""
    assert extract_year_from_string("1812") == "1812"
    assert extract_year_from_string("Born in 1812") == "1812"
    assert extract_year_from_string("1812-1870") == "1812"
    assert extract_year_from_string("No year here") is None


def test_extract_identity_fields(sample_person_record):
    """Test extracting identity fields."""
    record_id, record_source, other_ids = extract_identity_fields(sample_person_record)
    assert record_id == "jn19990001747"
    assert record_source == "CZ PrNK"
    assert isinstance(other_ids, list)


def test_extract_authorized_name(sample_person_record):
    """Test extracting authorized name from field 100."""
    name_data = extract_name_field(sample_person_record)
    assert name_data["a"] == "Dickens, Charles,"
    assert name_data["d"] == "1812-1870"
    assert name_data["7"] == "jn19990001747"


def test_extract_dates(sample_person_record):
    """Test extracting birth and death dates."""
    dates = extract_dates(sample_person_record, "1812-1870")
    assert dates["birth"] == "1812"
    assert dates["death"] == "1870"


def test_extract_dates_from_100_fallback():
    """Test date extraction falls back to 100$d when 046 is missing."""
    minimal_record = ExistingMARCRecord(
        record_id="test001",
        leader="",
        special_fields=[],
        normal_fields=[
            ExistingMARCRecordNormalField(
                tag="100",
                ind1="1",
                ind2=" ",
                subfields=[
                    MARCSubfield(code="a", value="Smith, John,"),
                    MARCSubfield(code="d", value="1900-1985"),
                ],
            ),
        ],
    )
    dates = extract_dates(minimal_record, "1900-1985")
    assert dates["birth"] == "1900"
    assert dates["death"] == "1985"


def test_extract_person_info_complete(sample_person_record):
    """Test complete person information extraction."""
    person = extract_person_info(sample_person_record, "AUT")

    # Check basic identity
    assert person.record_id == "jn19990001747"
    assert person.record_source == "AUT"

    # Check name
    assert person.name_field.a == "Dickens, Charles,"
    assert person.name_field.d == "1812-1870"

    # Check dates
    assert person.dates.birth == "1812"
    assert person.dates.death == "1870"

    # Check places
    assert person.places.birth == "Portsmouth"
    assert "England" in person.places.country

    # Check demographics
    assert "novelist" in person.occupation
    assert person.gender == "male"

    # Check biographical notes
    assert len(person.notes_bio) == 1
    assert "Victorian era" in person.notes_bio[0]


def test_extract_person_info_minimal():
    """Test extraction with minimal fields."""
    minimal_record = ExistingMARCRecord(
        record_id="test001",
        leader="",
        special_fields=[
            ExistingMARCRecordSpecialField(tag="001", value="test001"),
        ],
        normal_fields=[
            ExistingMARCRecordNormalField(
                tag="100",
                ind1="1",
                ind2=" ",
                subfields=[
                    MARCSubfield(code="a", value="Smith, John,"),
                ],
            ),
        ],
    )

    person = extract_person_info(minimal_record, "AUT")
    assert person.record_id == "test001"
    assert person.name_field.a == "Smith, John,"
    assert person.dates.birth is None
    assert person.dates.death is None
    assert person.occupation == []
    assert person.gender is None
