from dataclasses import dataclass

from app.schemas.domain.bibliography_extraction import BibliographyRecord
from app.transliterate.common import (
    TextTransliterator,
    transliterate_record as transliterate_record_values,
)
from app.transliterate.cyrillic import (
    CYRILLIC_LANGUAGE_BY_ISO639,
    CyrillicLanguage,
    get_cyrillic_text_transliterator,
)
from app.transliterate.greek import GREEK_ISO639_CODES, transliterate_greek_text


@dataclass(frozen=True)
class LanguageTransliteration:
    name: str
    iso639_codes: frozenset[str]
    transliterate_text: TextTransliterator


def _cyrillic_language_codes(language_name: str) -> frozenset[str]:
    return frozenset(
        code
        for code, language in CYRILLIC_LANGUAGE_BY_ISO639.items()
        if language.value == language_name
    )


SUPPORTED_LANGUAGE_TRANSLITERATIONS = (
    *(
        LanguageTransliteration(
            name=language.value,
            iso639_codes=_cyrillic_language_codes(language.value),
            transliterate_text=get_cyrillic_text_transliterator(language),
        )
        for language in CyrillicLanguage
    ),
    LanguageTransliteration(
        name="greek",
        iso639_codes=GREEK_ISO639_CODES,
        transliterate_text=transliterate_greek_text,
    ),
)

TEXT_TRANSLITERATOR_BY_ISO639 = {
    code: language.transliterate_text
    for language in SUPPORTED_LANGUAGE_TRANSLITERATIONS
    for code in language.iso639_codes
}


def get_text_transliterator(language_iso639: str | None) -> TextTransliterator | None:
    if not language_iso639:
        return None
    return TEXT_TRANSLITERATOR_BY_ISO639.get(language_iso639.lower())


def can_transliterate_language(language_iso639: str | None) -> bool:
    return get_text_transliterator(language_iso639) is not None


def transliterate_record(record: BibliographyRecord) -> BibliographyRecord:
    transliterate_text = get_text_transliterator(record.language)
    if transliterate_text is None:
        return record
    return transliterate_record_values(record, transliterate_text=transliterate_text)
