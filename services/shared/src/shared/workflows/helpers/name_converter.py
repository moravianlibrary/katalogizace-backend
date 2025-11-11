import re


class NameConverter:
    @staticmethod
    def to_inverted_form(original_name: str) -> str:
        name = original_name.strip()
        name = re.sub(r"\s+", " ", name)
        parts = name.title().split()
        if len(parts) >= 2:
            name = f"{parts[-1]}, {' '.join(parts[:-1])}"
        return name
