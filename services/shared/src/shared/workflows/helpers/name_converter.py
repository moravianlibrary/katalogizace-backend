import re

_HONORIFICS = {
    "dr.",
    "doc.",
    "mgr.",
    "ing.",
    "prof.",
    "phdr.",
    "ph.d.",
    "thdr.",
    "rndr.",
}


class NameConverter:
    @staticmethod
    def to_inverted_form(original_name: str) -> str:
        name = original_name.strip()
        name = re.sub(r"\s+", " ", name)
        parts = name.title().split()
        if len(parts) >= 2:
            name = f"{parts[-1]}, {' '.join(parts[:-1])}"
        return name

    @staticmethod
    def _strip_honorifics(name: str) -> str:
        parts = [
            p for p in name.replace(",", " ").split() if p.lower() not in _HONORIFICS
        ]
        return " ".join(parts).strip()
