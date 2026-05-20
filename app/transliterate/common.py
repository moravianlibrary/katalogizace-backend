from typing import Any, Callable

from app.schemas.domain.bibliography_extraction import BibliographyRecord


TextTransliterator = Callable[[str], str]


def transliterate_value(
    value: Any,
    *,
    transliterate_text: TextTransliterator,
) -> Any:
    if value is None:
        return None
    if isinstance(value, str):
        return transliterate_text(value)
    if isinstance(value, list):
        return [
            transliterate_value(
                item,
                transliterate_text=transliterate_text,
            )
            for item in value
        ]
    if isinstance(value, dict):
        return {
            key: transliterate_value(
                item,
                transliterate_text=transliterate_text,
            )
            for key, item in value.items()
        }
    return value


def transliterate_record(
    record: BibliographyRecord,
    *,
    transliterate_text: TextTransliterator,
) -> BibliographyRecord:
    data = record.model_dump()
    transliterated_data = transliterate_value(
        data,
        transliterate_text=transliterate_text,
    )
    return BibliographyRecord.model_validate(transliterated_data)
