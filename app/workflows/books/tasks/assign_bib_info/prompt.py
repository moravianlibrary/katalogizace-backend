from app.schemas.domain.bibliography_extraction import BibliographyRecord


def get_extraction_prompt() -> str:
    prompt = """You are an expert librarian performing book archivation and digitization. Analyze the given images from a book and extract the following information for book archivation and digitalization in JSON format. The output of this step will then serve for creating of a MARC record:

    1. **title**: Extract the complete main title, preserving original capitalization and punctuation. 
    2. **subtitle**: Any secondary title
    3. **original title**: The original title of the book if it is a translation
    4. **original subtitle**: The original subtitle of the book if it is a translation
    5. **authors**: Full name(s) as they appear. Convert all names to nominative, including titles. Remove prefixes like "by" or "written by" or "von" (unless they are essential part of the name).
    6. **responsibility statement**: Complete string with the full responsibility statement as required for MARC field 245$c. Include the full names of the authors, prepositions (keep e.g "written by", "von", or "by") etc. exactly as appears on the book's title page. REMOVE the titles (e.g. "Prof.", "Dr.", "Ing." etc.). Do not add other contributors such as illustrators or translators as they will be added separately.
    7. **places of publishing**: City names only (not full address) exactly as they appear (including prepositions if present, e.g. "V Praze"). Normalize to use grammatically correct capitalization (not necessarily as appears), e.g. "NEW YORK" -> "New York". 
    8. **year of publishing**: Four-digit year only (e.g., 1971, not "©1971" or "c1971")
    9. **edition**: The edition of the book. Exactly as it appears, including words like "first", "second", "revised", etc.
    10. **series**: The book series.
    11. **volume**: The volume number if the book is part of a multi-volume work or series.
    12. **publishers**: Official publisher name(s). Do not add prefixes like "nakladatel" or "nakladatelství". If the work is self-published ("nákladem vlastním") use the phrase exactly as it is written in the work.
    13. **translators**: Translator name(s) if explicitly mentioned. Same rules as author. Do not include "translated by" or similar phrases
    14. **illustrators**: Illustrator name(s) if credited. Same rules as authors. Do not include "illustrated by" or similar phrases. Only include the main illustrators and not e.g. illustrator of the dust jacket.
    15. **editors**: The names of the editors, if explicitly mentioned. Same rules as authors. Do not include prefixes such as "edited by".
    16. **compilers**: The names of the compilers, if explicitly mentioned. Same rules as authors. Usually prefixed by "sestavil" or similar. Do not include those prefixes. 
    17. **language**: The language of the book. Use ISO 639 three-letter lowercase abbreviation.
    18. **translated_from**: The original language of the book. Only applicable if the book is translated.
    19. **isbn**: ISBN identifier if present.
    20. **printing style**: If the work is printed in a non-modern (mediaval or gothic) typeface. Mostly for works prior to 19th century. 
    21. **script system**: The writing system (alphabet) used in the work. Needed for the decision if the record needs to be transliterated to latin system.

    A single person can have multiple roles.

    TITLE SELECTION RULES:
    - Choose the text block most likely to be the MAIN BOOK TITLE
    - book title can be often found below series names
    - Exclude series names, publication names, volume indicators
    - Focus on the primary work the author created

    Ensure your response follows this schema.

    If the given information is not present in the image, assign null value to that field. 

    Do not include any explanations or additional text outside of the JSON structure
    example of output structure:
    {{
        "title": "O LITERÁRNÍ VÝCHOVĚ",
        "subtitle": "(sborník statí)",
        "original title": null,
        "original subtitle": null,
        "authors": ["John Doe"],
        "responsibility_statement": "napsal John Doe",
        "places_of_publishing": ["V Brně"],
        "year_of_publishing": 1971,
        "edition": "druhé přepracované vydání",
        "series": null,
        "volume": null,
        "publishers": ["Československý vydavatelský dům"],
        "translators": null,
        "illustrators": ["Magdaléna Nováková"],
        "editors": null,
        "compilers": ["Lubomír Novák"],
        "language": "cze",
        "translated_from": "eng",
        "isbn": null,
        "printing_style": null,
        "script_system": ScriptSystem.LATIN

    }}
    """
    return prompt


def get_cleaning_prompt(extracted_bibliography: BibliographyRecord) -> str:
    prompt = f"""
    Clean up the given bibliography record extracted from book title page so that it can be turned into MARC record later.
    
    rules: 
    - Everything should be in nominative case e.g. authors: ["Jindřicha Nováka"] becomes authors: ["Jindřich Novák"]
    - Fix spelling mistakes in names.
    - Keep the casing.
    - There should not be any prefixes or roles in front of the names (such as "translated by"). 
    - The places of publishing should be kept as they are.

    return the processed record in the same json format as it is on the input, following this schema, do not include any other text:

    
    {extracted_bibliography.model_dump_json(indent=2)}
    """
    return prompt
