from enum import Enum
from typing import Callable, Dict, List, Optional, Tuple

from pydantic import BaseModel, Field


class CyrillicLanguage(str, Enum):
    BELARUSIAN = "belarusian"
    BULGARIAN = "bulgarian"
    MACEDONIAN = "macedonian"
    RUSSIAN = "russian"
    SERBIAN_BOSNIAN_MONTENEGRIN = "serbian_bosnian_montenegrin"
    UKRAINIAN_RUSYN = "ukrainian_rusyn"


CYRILLIC_LANGUAGE_BY_ISO639 = {
    "bel": CyrillicLanguage.BELARUSIAN,
    "bul": CyrillicLanguage.BULGARIAN,
    "mkd": CyrillicLanguage.MACEDONIAN,
    "mac": CyrillicLanguage.MACEDONIAN,
    "rus": CyrillicLanguage.RUSSIAN,
    "srp": CyrillicLanguage.SERBIAN_BOSNIAN_MONTENEGRIN,
    "ukr": CyrillicLanguage.UKRAINIAN_RUSYN,
    "mne": CyrillicLanguage.SERBIAN_BOSNIAN_MONTENEGRIN,
    "bos": CyrillicLanguage.SERBIAN_BOSNIAN_MONTENEGRIN,
}


def get_cyrillic_text_transliterator(language: CyrillicLanguage) -> Callable[[str], str]:
    return lambda text: transliterate_cyrillic_text(text, language).transliterated_text


class CyrillicTransliterationRequest(BaseModel):
    text: str = Field(..., description="Cyrillic text to transliterate.")
    language: CyrillicLanguage = Field(
        ..., description="Language-specific transliteration rules to apply."
    )
    preserve_unknown: bool = Field(
        default=True,
        description="Keep unsupported/unknown characters unchanged instead of dropping them.",
    )


class CyrillicTransliterationResult(BaseModel):
    source_text: str
    language: CyrillicLanguage
    transliterated_text: str
    notes: List[str] = Field(default_factory=list)


VOWELS_BY_LANGUAGE = {
    CyrillicLanguage.BELARUSIAN: set("АаЕеЁёІіОоУуЫыЭэЮюЯя"),
    CyrillicLanguage.BULGARIAN: set("АаЕеИиОоУуЪъЮюЯя"),
    CyrillicLanguage.MACEDONIAN: set("АаЕеИиОоУуЃѓЅѕЈјЉљЊњЌќЏџ"),
    CyrillicLanguage.RUSSIAN: set("АаЕеЁёИиОоУуЫыЭэЮюЯя"),
    CyrillicLanguage.SERBIAN_BOSNIAN_MONTENEGRIN: set("АаЕеИиОоУуЈјЉљЊњЂђЋћЏџ"),
    CyrillicLanguage.UKRAINIAN_RUSYN: set("АаЄєИиІіЇїОоУуЮюЯяҐґ"),
}

SOFT_SIGN = "Ьь"
HARD_SIGN = "Ъъ"
APOSTROPHES = {"'", "’", "ʼ", "՚", "ʹ", "`"}

BASE_MAP: Dict[CyrillicLanguage, Dict[str, str]] = {
    CyrillicLanguage.BELARUSIAN: {
        "А": "A",
        "а": "a",
        "Б": "B",
        "б": "b",
        "В": "V",
        "в": "v",
        "Г": "H",
        "г": "h",
        "Д": "D",
        "д": "d",
        "Е": "E",
        "е": "e",
        "Ѣ": "Ě",
        "ѣ": "ě",
        "Ё": "E",
        "ё": "e",
        "Ж": "Ž",
        "ж": "ž",
        "З": "Z",
        "з": "z",
        "І": "Ì",
        "і": "ì",
        "Й": "J",
        "й": "j",
        "К": "K",
        "к": "k",
        "Л": "L",
        "л": "l",
        "М": "M",
        "м": "m",
        "Н": "N",
        "н": "n",
        "О": "O",
        "о": "o",
        "П": "P",
        "п": "p",
        "Р": "R",
        "р": "r",
        "С": "S",
        "с": "s",
        "Т": "T",
        "т": "t",
        "У": "U",
        "у": "u",
        "Ў": "Ŭ",
        "ў": "ŭ",
        "Ф": "F",
        "ф": "f",
        "Х": "Ch",
        "х": "ch",
        "Ц": "C",
        "ц": "c",
        "Ч": "Č",
        "ч": "č",
        "Ш": "Š",
        "ш": "š",
        "Щ": "Šč",
        "щ": "šč",
        "Ъ": "Ă",
        "ъ": "ă",
        "Ы": "Y",
        "ы": "y",
        "Ь": "‘",
        "ь": "‘",
        "Э": "È",
        "э": "è",
        "Ю": "Ju",
        "ю": "ju",
        "Я": "Ja",
        "я": "ja",
    },
    CyrillicLanguage.BULGARIAN: {
        "А": "A",
        "а": "a",
        "Б": "B",
        "б": "b",
        "В": "V",
        "в": "v",
        "Г": "G",
        "г": "g",
        "Д": "D",
        "д": "d",
        "Е": "E",
        "е": "e",
        "Ѣ": "Ě",
        "ѣ": "ě",
        "Ж": "Ž",
        "ж": "ž",
        "З": "Z",
        "з": "z",
        "И": "I",
        "и": "i",
        "І": "I",
        "і": "i",
        "Й": "J",
        "й": "j",
        "К": "K",
        "к": "k",
        "Л": "L",
        "л": "l",
        "М": "M",
        "м": "m",
        "Н": "N",
        "н": "n",
        "О": "O",
        "о": "o",
        "П": "P",
        "п": "p",
        "Р": "R",
        "р": "r",
        "С": "S",
        "с": "s",
        "Т": "T",
        "т": "t",
        "У": "U",
        "у": "u",
        "Ф": "F",
        "ф": "f",
        "Х": "Ch",
        "х": "ch",
        "Ц": "C",
        "ц": "c",
        "Ч": "Č",
        "ч": "č",
        "Ш": "Š",
        "ш": "š",
        "Щ": "Št",
        "щ": "št",
        "Ъ": "Ă",
        "ъ": "ă",
        "Ь": "‘",
        "ь": "‘",
        "Ю": "Ju",
        "ю": "ju",
        "Я": "Ja",
        "я": "ja",
    },
    CyrillicLanguage.MACEDONIAN: {
        "А": "A",
        "а": "a",
        "Б": "B",
        "б": "b",
        "В": "V",
        "в": "v",
        "Г": "G",
        "г": "g",
        "Ѓ": "Ǵ",
        "ѓ": "ǵ",
        "Д": "D",
        "д": "d",
        "Ѣ": "Ě",
        "ѣ": "ě",
        "Е": "E",
        "е": "e",
        "Ж": "Ž",
        "ж": "ž",
        "З": "Z",
        "з": "z",
        "Ѕ": "Dz",
        "ѕ": "dz",
        "И": "I",
        "и": "i",
        "Ј": "J",
        "ј": "j",
        "К": "K",
        "к": "k",
        "Л": "L",
        "л": "l",
        "Љ": "Lj",
        "љ": "lj",
        "М": "M",
        "м": "m",
        "Н": "N",
        "н": "n",
        "Њ": "Nj",
        "њ": "nj",
        "О": "O",
        "о": "o",
        "П": "P",
        "п": "p",
        "Р": "R",
        "р": "r",
        "С": "S",
        "с": "s",
        "Т": "T",
        "т": "t",
        "Ќ": "Ḱ",
        "ќ": "ḱ",
        "У": "U",
        "у": "u",
        "Ф": "F",
        "ф": "f",
        "Х": "Ch",
        "х": "ch",
        "Ц": "C",
        "ц": "c",
        "Ч": "Č",
        "ч": "č",
        "Џ": "Dž",
        "џ": "dž",
        "Ш": "Š",
        "ш": "š",
    },
    CyrillicLanguage.RUSSIAN: {
        "А": "A",
        "а": "a",
        "Б": "B",
        "б": "b",
        "В": "V",
        "в": "v",
        "Г": "G",
        "г": "g",
        "Д": "D",
        "д": "d",
        "Е": "E",
        "е": "e",
        "Ѣ": "Ě",
        "ѣ": "ě",
        "Ё": "E",
        "ё": "e",
        "Ж": "Ž",
        "ж": "ž",
        "З": "Z",
        "з": "z",
        "И": "I",
        "и": "i",
        "І": "I",
        "і": "i",
        "Й": "J",
        "й": "j",
        "К": "K",
        "к": "k",
        "Л": "L",
        "л": "l",
        "М": "M",
        "м": "m",
        "Н": "N",
        "н": "n",
        "О": "O",
        "о": "o",
        "П": "P",
        "п": "p",
        "Р": "R",
        "р": "r",
        "С": "S",
        "с": "s",
        "Т": "T",
        "т": "t",
        "У": "U",
        "у": "u",
        "Ф": "F",
        "ф": "f",
        "Х": "Ch",
        "х": "ch",
        "Ц": "C",
        "ц": "c",
        "Ч": "Č",
        "ч": "č",
        "Ш": "Š",
        "ш": "š",
        "Щ": "Šč",
        "щ": "šč",
        "Ъ": "“",
        "ъ": "“",
        "Ы": "Y",
        "ы": "y",
        "Ь": "‘",
        "ь": "‘",
        "Э": "È",
        "э": "è",
        "Ю": "Ju",
        "ю": "ju",
        "Я": "Ja",
        "я": "ja",
    },
    CyrillicLanguage.SERBIAN_BOSNIAN_MONTENEGRIN: {
        "А": "A",
        "а": "a",
        "Б": "B",
        "б": "b",
        "В": "V",
        "в": "v",
        "Г": "G",
        "г": "g",
        "Д": "D",
        "д": "d",
        "Ђ": "Đ",
        "ђ": "đ",
        "Ѣ": "Ě",
        "ѣ": "ě",
        "Е": "E",
        "е": "e",
        "Ж": "Ž",
        "ж": "ž",
        "З": "Z",
        "з": "z",
        "И": "I",
        "и": "i",
        "Ј": "J",
        "ј": "j",
        "К": "K",
        "к": "k",
        "Л": "L",
        "л": "l",
        "Љ": "Lj",
        "љ": "lj",
        "М": "M",
        "м": "m",
        "Н": "N",
        "н": "n",
        "Њ": "Nj",
        "њ": "nj",
        "О": "O",
        "о": "o",
        "П": "P",
        "п": "p",
        "Р": "R",
        "р": "r",
        "С": "S",
        "с": "s",
        "Т": "T",
        "т": "t",
        "Ћ": "Ć",
        "ћ": "ć",
        "У": "U",
        "у": "u",
        "Ф": "F",
        "ф": "f",
        "Х": "H",
        "х": "h",
        "Ц": "C",
        "ц": "c",
        "Ч": "Č",
        "ч": "č",
        "Џ": "Dž",
        "џ": "dž",
        "Ш": "Š",
        "ш": "š",
    },
    CyrillicLanguage.UKRAINIAN_RUSYN: {
        "А": "A",
        "а": "a",
        "Б": "B",
        "б": "b",
        "В": "V",
        "в": "v",
        "Г": "H",
        "г": "h",
        "Ґ": "G",
        "ґ": "g",
        "Д": "D",
        "д": "d",
        "Ѣ": "Ě",
        "ѣ": "ě",
        "Е": "E",
        "е": "e",
        "Є": "Je",
        "є": "je",
        "Ж": "Ž",
        "ж": "ž",
        "З": "Z",
        "з": "z",
        "И": "Y",
        "и": "y",
        "І": "Ì",
        "і": "ì",
        "Ї": "Ji",
        "ї": "ji",
        "Й": "J",
        "й": "j",
        "К": "K",
        "к": "k",
        "Л": "L",
        "л": "l",
        "М": "M",
        "м": "m",
        "Н": "N",
        "н": "n",
        "О": "O",
        "о": "o",
        "П": "P",
        "п": "p",
        "Р": "R",
        "р": "r",
        "С": "S",
        "с": "s",
        "Т": "T",
        "т": "t",
        "У": "U",
        "у": "u",
        "Ф": "F",
        "ф": "f",
        "Х": "Ch",
        "х": "ch",
        "Ц": "C",
        "ц": "c",
        "Ч": "Č",
        "ч": "č",
        "Ш": "Š",
        "ш": "š",
        "Щ": "Šč",
        "щ": "šč",
        "Ь": "‘",
        "ь": "‘",
        "Ю": "Ju",
        "ю": "ju",
        "Я": "Ja",
        "я": "ja",
        "Ы": "Ỳ",
        "ы": "ỳ",
    },
}


def _is_cyrillic_letter(ch: str) -> bool:
    code = ord(ch)
    return (
        0x0400 <= code <= 0x04FF
        or 0x0500 <= code <= 0x052F
        or 0x2DE0 <= code <= 0x2DFF
        or 0xA640 <= code <= 0xA69F
    )


def _is_word_char(ch: str) -> bool:
    return _is_cyrillic_letter(ch)


def _is_word_start(text: str, idx: int) -> bool:
    return idx == 0 or not _is_word_char(text[idx - 1])


def _prev_word_char(text: str, idx: int) -> Optional[str]:
    if idx == 0:
        return None
    prev = text[idx - 1]
    return prev if _is_word_char(prev) or prev in APOSTROPHES else None


def _is_uppercase_word(text: str, idx: int) -> bool:
    start = idx
    while start > 0 and _is_word_char(text[start - 1]):
        start -= 1

    end = idx + 1
    while end < len(text) and _is_word_char(text[end]):
        end += 1

    cased_letters = [
        char
        for char in text[start:end]
        if _is_cyrillic_letter(char) and char.lower() != char.upper()
    ]
    return bool(cased_letters) and all(char.isupper() for char in cased_letters)


def _after_vowel_soft_hard_or_apostrophe(
    prev: Optional[str], language: CyrillicLanguage
) -> bool:
    if prev is None:
        return False
    return (
        prev in VOWELS_BY_LANGUAGE[language]
        or prev in SOFT_SIGN
        or prev in HARD_SIGN
        or prev in APOSTROPHES
    )


def transliterate_char_with_context(
    char: str,
    language: CyrillicLanguage,
    previous_char: Optional[str] = None,
    position_in_word: Optional[int] = None,
) -> Tuple[str, str]:
    """
    Transliterate a single Cyrillic character using language-specific rules.

    Returns:
        (transliteration, explanation)
    """
    if language in {CyrillicLanguage.BELARUSIAN, CyrillicLanguage.RUSSIAN} and char in {
        "Е",
        "е",
        "Ё",
        "ё",
    }:
        is_start = position_in_word == 0
        trigger = is_start or _after_vowel_soft_hard_or_apostrophe(
            previous_char, language
        )
        if char.isupper():
            return (
                "Je" if trigger else "E",
                "Context rule for Е/Ё at word start / after vowel / ь / ъ / apostrophe.",
            )
        return (
            "je" if trigger else "e",
            "Context rule for е/ё at word start / after vowel / ь / ъ / apostrophe.",
        )

    # Russian И/и becomes Ji/ji after soft sign.
    if (
        language == CyrillicLanguage.RUSSIAN
        and char in {"И", "и"}
        and previous_char in list(SOFT_SIGN)
    ):
        return (
            "Ji" if char == "И" else "ji",
            "Russian rule: И/и -> Ji/ji after soft sign.",
        )

    mapped = BASE_MAP.get(language, {}).get(char)
    if mapped is not None:
        return mapped, "Direct table lookup."
    return char, "Unsupported character for selected language; preserved unchanged."


def transliterate_cyrillic_text(
    text: str,
    language: CyrillicLanguage,
    preserve_unknown: bool = True,
) -> CyrillicTransliterationResult:
    out: List[str] = []
    notes: List[str] = []

    for idx, ch in enumerate(text):
        if not _is_cyrillic_letter(ch):
            out.append(ch)
            continue

        prev = _prev_word_char(text, idx)
        pos = 0 if _is_word_start(text, idx) else 1
        translit, reason = transliterate_char_with_context(
            char=ch,
            language=language,
            previous_char=prev,
            position_in_word=pos,
        )
        if ch.isupper() and _is_uppercase_word(text, idx):
            translit = translit.upper()

        if translit == ch and not preserve_unknown:
            continue

        out.append(translit)
        if "Context rule" in reason or "Russian rule" in reason:
            note = f"{ch} -> {translit}: {reason}"
            if note not in notes:
                notes.append(note)

    return CyrillicTransliterationResult(
        source_text=text,
        language=language,
        transliterated_text="".join(out),
        notes=notes,
    )
