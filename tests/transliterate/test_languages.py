from app.schemas.domain.bibliography_extraction import (
    BibliographyRecord,
    PublishingGroup,
    PublishingInfo,
)
from app.transliterate.languages import (
    can_transliterate_language,
    get_text_transliterator,
    transliterate_record,
)
from app.transliterate.cyrillic import CyrillicLanguage, transliterate_cyrillic_text


def test_language_registry_supports_cyrillic_and_greek_iso639_codes():
    assert can_transliterate_language("rus")
    assert can_transliterate_language("ell")
    assert can_transliterate_language("GRE")
    assert not can_transliterate_language("eng")
    assert get_text_transliterator(None) is None


def test_transliterate_record_uses_same_record_logic_for_cyrillic_and_greek():
    russian_record = BibliographyRecord(
        title="Евгений Онегин",
        authors=["Пушкин"],
        publishing_info=[
            PublishingInfo(
                groups=[
                    PublishingGroup(
                        places_of_publishing=["Москва"],
                        publisher_names=["Книга"],
                    )
                ]
            )
        ],
        language="rus",
    )
    greek_record = BibliographyRecord(
        title="Αθήνα",
        authors=["Μαρία"],
        language="ell",
    )

    transliterated_russian = transliterate_record(russian_record)
    transliterated_greek = transliterate_record(greek_record)

    assert transliterated_russian.title == "Jevgenij Onegin"
    assert transliterated_russian.authors == ["Puškin"]
    assert transliterated_russian.publishing_info[0].groups[0].places_of_publishing == [
        "Moskva"
    ]
    assert transliterated_russian.publishing_info[0].groups[0].publisher_names == [
        "Kniga"
    ]
    assert transliterated_greek.title == "Athina"
    assert transliterated_greek.authors == ["Maria"]


def test_transliterate_record_returns_unsupported_language_unchanged():
    record = BibliographyRecord(title="Already Latin", language="eng")

    assert transliterate_record(record) is record


def test_transliterate_cyrillic_preserves_all_caps_words():
    assert (
        transliterate_cyrillic_text(
            "ИЗДАНИЕ ПЯТОЕ", CyrillicLanguage.RUSSIAN
        ).transliterated_text
        == "IZDANIJE PJATOJE"
    )


def test_transliterate_russian_supports_historic_i():
    assert (
        transliterate_cyrillic_text(
            "ИЗДАНІЕ ПЯТОЕ", CyrillicLanguage.RUSSIAN
        ).transliterated_text
        == "IZDANIE PJATOJE"
    )


def test_transliterate_cyrillic_keeps_titlecase_words_titlecase():
    assert (
        transliterate_cyrillic_text(
            "Издание пятое", CyrillicLanguage.RUSSIAN
        ).transliterated_text
        == "Izdanije pjatoje"
    )
