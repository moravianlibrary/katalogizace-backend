

def get_extraction_prompt() -> str:
    prompt = """You are an expert librarian performing book archivation and digitization. Analyze the given images from a book and extract the following information for book archivation and digitalization in JSON format. The output of this step will then serve for creating of a MARC record:

    1. **title**: Extract the complete main title, preserving original capitalization and punctuation. 
    2. **subtitle**: Any secondary title
    3. **original title**: The original title of the book if it is a translation. Include only if the original title is present in the images, do not translate yourself.
    4. **original subtitle**: The original subtitle of the book if it is a translation. Include only if the original subtitle is present in the images, do not translate yourself.
    5. **authors**: Full name(s) as they appear. Convert all names to nominative, including titles. Remove prefixes like "by" or "written by" or "von" (unless they are essential part of the name).
    6. **responsibility statement**: Complete string with the full responsibility statement as required for MARC field 245$c. Include the full names of the authors, translators, editors etc. with prepositions (keep e.g "written by", "translated by", "von", or "by") exactly as appears on the book's title page. REMOVE the titles (e.g. "Prof.", "Dr.", "Ing." etc.). Do not include publishing information or information about series / editions. Separate multiple responsibility roles with semicolon. If the author is part of the title, it does NOT go into responsibility statement.
    7. **publishing_info**: Publication statement object(s). Each object becomes one MARC 264 field and should contain:
        - **groups**: One or more place/publisher groups. Use one group when multiple places share the same publisher, e.g. "Kassel ; Praha : Bärenreiter". Use multiple groups when different places have different publishers, e.g. "Bratislava : Smena ; [Praha] : Mladá fronta".
            - **places_of_publishing**: City name(s) only (not full address) exactly as they appear (including prepositions or brackets if present, e.g. "V Praze", "[Praha]"). Normalize to use grammatically correct capitalization (not necessarily as appears), e.g. "NEW YORK" -> "New York".
            - **publisher_names**: Official publisher name(s). Do not add prefixes like "nakladatel" or "nakladatelství". If the work is self-published ("nákladem vlastním") use the phrase exactly as it is written in the work. Use "[nakladatel není známý]" if the publisher is explicitly unknown.
        - **year_of_publishing**: Publication date string as it should appear in MARC 264$c, preserving brackets, ranges, uncertainty, or source wording when present (e.g. "1971", "[2002]", "1961-1992", "[2001 nebo 2002]", "2018/2019").
    8. **edition**: The edition of the book. Exactly as it appears, including words like "first", "second", "revised", etc.
    9. **series**: The book series.
    10. **volume**: The volume number if the book is part of a multi-volume work or series.
    11. **translators**: Translator name(s) if explicitly mentioned. Same rules as author. Do not include "translated by" or similar phrases
    12. **illustrators**: Illustrator name(s) if credited. Same rules as authors. Do not include "illustrated by" or similar phrases. Only include the main illustrators and not e.g. illustrator of the dust jacket.
    13. **editors**: The names of the editors, if explicitly mentioned. Same rules as authors. Do not include prefixes such as "edited by".
    14. **compilers**: The names of the compilers, if explicitly mentioned. Same rules as authors. Usually prefixed by "sestavil" or similar. Do not include those prefixes. 
    15. **language**: The language of the book. Use ISO 639 three-letter lowercase abbreviation.
    16. **translated_from**: The original language of the book. Only applicable if the book is translated.
    17. **isbn**: ISBN identifier if present.
    18. **printing style**: If the work is printed in a non-modern (mediaval or gothic) typeface. Mostly for works prior to 19th century. 
    19. **script system**: The writing system (alphabet) used in the work. Needed for the decision if the record needs to be transliterated to latin system.

    A single person can have multiple roles.

    TITLE SELECTION RULES:
    - Choose the text block most likely to be the MAIN BOOK TITLE
    - book title can be often found below series names
    - Exclude series names, publication names, volume indicators
    - Focus on the primary work the author created

    Ensure your response follows this schema.

    If a scalar field is not present in the image, assign null value to that field.
    If a list field has no values, assign an empty list [].
    If no publication statement is present, assign [] to publishing_info.

    Do not include any explanations or additional text outside of the JSON structure
    example of output structure:
    {{
        "title": "O LITERÁRNÍ VÝCHOVĚ",
        "subtitle": "(sborník statí)",
        "original_title": null,
        "original_subtitle": null,
        "authors": ["John Doe"],
        "responsibility_statement": "napsal John Doe ; ilustrovala Magdaléna Nováková",
        "edition": "druhé přepracované vydání",
        "series": null,
        "volume": null,
        "publishing_info": [
            {{
                "groups": [
                    {{
                        "places_of_publishing": ["V Brně"],
                        "publisher_names": ["Československý vydavatelský dům"]
                    }}
                ],
                "year_of_publishing": "1971"
            }}
        ],
        "translators": [],
        "illustrators": ["Magdaléna Nováková"],
        "editors": [],
        "compilers": ["Lubomír Novák"],
        "number_of_pages": null,
        "language": "cze",
        "translated_from": "eng",
        "isbn": null,
        "printing_style": null,
        "script_system": "latin"

    }}
    """
    return prompt
