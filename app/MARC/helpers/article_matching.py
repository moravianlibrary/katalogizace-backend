import re
from typing import Iterable

ARTICLES: dict[str, list[str]] = {
    "en": [
        "a", "an", "the",
    ],
    "de": [
        "der", "die", "das", "den", "dem", "des",
        "ein", "eine", "einer", "eines", "einem", "einen",
    ],
    "fr": [
        "le", "la", "les",
        "un", "une", "des",
        "du", "de la", "de l’", "de l'",
        "l’", "l'",
    ],
    "es": [
        "el", "la", "los", "las",
        "un", "una", "unos", "unas",
    ],
    "it": [
        "il", "lo", "la", "l’", "l'",
        "i", "gli", "le",
        "un", "uno", "una", "un’", "un'",
    ],
    "pt": [
        "o", "a", "os", "as",
        "um", "uma", "uns", "umas",
    ],
    "nl": [
        "de", "het", "een",
    ],
    "sv": [
        "en", "ett",
    ],
    "da": [
        "en", "et",
    ],
    "no": [
        "en", "ei", "et",
    ],
}



def make_article_re(languages: Iterable[str] | None = None) -> re.Pattern[str]:
    if languages is None:
        languages = ARTICLES.keys()

    articles: set[str] = {
        article.casefold()
        for lang in languages
        for article in ARTICLES[lang]
    }

    alternatives: list[str] = sorted(
        [re.escape(article) for article in articles],
        key=lambda s: len(s),
        reverse=True,
    )

    article_pattern: str = "|".join(alternatives)

    return re.compile(
        rf"^\s*(?P<article>{article_pattern})(?![^\W\d_])",
        re.IGNORECASE,
    )

ARTICLE_RE = make_article_re()

def starts_with_article(text: str) -> bool:
    return ARTICLE_RE.match(text) is not None

def strip_initial_article(text: str) -> str:
    return ARTICLE_RE.sub("", text, count=1).lstrip(" \t\n\r\f\v-–—:;,.")

if __name__ == "__main__":
    test_cases = [
        "The Great Gatsby",
        "Der Zauberberg",
        "Le Petit Prince",
        "El Quijote",
        "Il Gattopardo",
        "O Alquimista",
        "De ontdekking van de hemel",
    ]
    for title in test_cases:
        print(f"Original: '{title}'")
        print(f"Starts with article: {starts_with_article(title)}")
        print(f"Stripped: '{strip_initial_article(title)}'")
        print()
