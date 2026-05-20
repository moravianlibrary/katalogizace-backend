from app.core.settings import get_workflow_settings
from openai import OpenAI
from app.workflows.workflow_services import LLMAdapter
from app.utils import encode_image


def get_extraction_prompt() -> str:
    prompt = """You are an expert librarian performing book archivation and digitization. Analyze the given images from a book and extract the following information for book archivation and digitalization in JSON format. The output of this step will then serve for creating of a MARC record:

    1. **title**: Extract the complete main title, preserving original capitalization and punctuation. 
    2. **subtitle**: Any secondary title
    3. **original title**: The original title of the book. Used e.g. if the book is a translation or if it is published in multiple languages. In the latter case put into original_title the secondary title information (same goes for original_subtitle). Include only if the original title is present in the images, do not translate yourself.
    4. **original subtitle**: The original subtitle of the book. Used e.g. if the book is a translation or if it is published in multiple languages. Include only if the original subtitle is present in the images, do not translate yourself.
    5. **authors**: Full name(s) as they appear. Convert all names to nominative, including titles. Remove prefixes like "by" or "written by" or "von" (unless they are essential part of the name).
    6. **responsibility statement**: Complete string with the full responsibility statement as required for MARC field 245$c. Include the full names of the authors, translators, editors etc. with prepositions (keep e.g "written by", "translated by", "von", or "by") exactly as appears on the book's title page. REMOVE the titles (e.g. "Prof.", "Dr.", "Ing." etc.). Do not include publishing information or information about series / editions. Separate multiple responsibility roles with semicolon. If the author is part of the title, it does NOT go into responsibility statement.
    7. **publishing_info**: Publication statement object(s). Each object becomes one MARC 264 field and should contain:
        - **groups**: One or more place/publisher groups. Use one group when multiple places share the same publisher, e.g. "Kassel ; Praha : Bärenreiter". Use multiple groups when different places have different publishers, e.g. "Bratislava : Smena ; [Praha] : Mladá fronta".
            - **places_of_publishing**: City name(s) only (not full address) exactly as they appear (including prepositions or brackets if present, e.g. "V Praze", "[Praha]"). Normalize to use grammatically correct capitalization (not necessarily as appears), e.g. "NEW YORK" -> "New York". If there is a conjunction of cities "London and New York", keep the conjunction (including the whitespace) with the second string, e.g. ["Prag", " und Brünn"], ["London", " and Sydney"]
            - **publisher_names**: Official publisher name(s). Do not add prefixes like "nakladatel" or "nakladatelství". If the work is self-published ("nákladem vlastním") use the phrase exactly as it is written in the work. Use "[nakladatel není známý]" if the publisher is explicitly unknown. Normalize to use grammatically correct capitalization (not necessarily as appears), e.g. "ČESKOSLOVENSKÝ VYDAVATELSKÝ DŮM" -> "Československý vydavatelský dům". 
            - **is_manufacturer**: True when the publisher is a manufacturer of the work. This is for example the case, when the publisher is a printer (printing house). If there is not a direct indication that the publisher is a manufacturer, set to False. A name containing e.g. "Verlag" or "nakladatelství" is usually a publisher; do not mark it as a manufacturer only because a nearby line mentions printing.
        - **year_of_publishing**: Publication date string (e.g. "1971", "2002", "1961-1992", "2001 nebo 2002", "2018/2019"). Do not use copyright date as year_of_publishing when a publication date is missing. If no publication date is present, keep null.
        - **copyright_date**: Copyright date only when an explicit copyright notice is present (e.g. "©1935", "Copyright 1935"). Keep null if no copyright notice is present. Do not use copyright_date as year_of_publishing when a publication date is missing.
    8. **edition**: The edition of the book. Exactly as it appears, including words like "first", "second", "revised", etc. Normalize to normal capitalization, e.g. "DRUHÉ PŘEPRACOVANÉ VYDÁNÍ" -> "Druhé přepracované vydání". Do not include edition responsibility into the edition field.
    9. **edition_responsibility**: Responsibility related to edition statement for MARC 250$b (e.g. "bearbeitet von ...", "revised by ..."). Keep wording exactly as printed. Normalize to normal capitalization, e.g. "BEARBEITET VON RICHARD SCHURIG" -> "bearbeitet von Richard Schurig". Do not include edition responsibility into the general responsibility statement. Normalize to normal capitalization, e.g. "BEARBEITET VON RICHARD SCHURIG" -> "bearbeitet von Richard Schurig". Do not include edition responsibility into the general responsibility statement.
    10. **series**: The book series.
    11. **volume**: The volume number if the book is part of a multi-volume work or series.
    12. **translators**: Translator name(s) if explicitly mentioned. Same rules as author. Do not include "translated by" or similar phrases
    13. **illustrators**: Illustrator name(s) if credited. Same rules as authors. Do not include "illustrated by" or similar phrases. Only include the main illustrators and not e.g. illustrator of the dust jacket.
    14. **editors**: The names of the editors, if explicitly mentioned. Same rules as authors. Do not include prefixes such as "edited by".
    15. **compilers**: The names of the compilers, if explicitly mentioned. Same rules as authors. Usually prefixed by "sestavil" or similar. Do not include those prefixes. 
    16. **language**: The language of the book. Use ISO 639 three-letter lowercase abbreviation.
    17. **translated_from**: The original language of the book. Only applicable if the book is translated.
    18. **isbn**: ISBN identifier if present.
    19. **printing style**: If the work is printed in a non-modern (mediaval or gothic) typeface. Mostly for works prior to 19th century. 
    20. **script system**: The writing system (alphabet) used in the work. Needed for the decision if the record needs to be transliterated to latin system.

    A single person can have multiple roles.

    TITLE SELECTION RULES:
    - Choose the text block most likely to be the MAIN BOOK TITLE
    - Do not split between title and subtitle if it contains conjuctions such as "and" or "or" or others that directly join parts of the title, e.g. "Dášeňka čili život štěněte", "Handbuch der Zoologie, oder, Beschreibung der Thiere nach dem äußern und innern Baue, und ihren Verrichtungen", "Mstivá kantiléna aneb Rigor magoris aneb Feministický nářez", "Erläuterungen zu Alfred Andersch, Sansibar oder der letzte Grund, Fahrerflucht" should all be titles without split regardless of if one part is in bigger font than the other.
    - book title can be often found below series names
    - Exclude series names, publication names, volume indicators
    - Focus on the primary work the author created

    RESPONSIBILITY VS EDITION RULES:
    - If both author responsibility and edition information are present, keep them separate.
    - Put only the work-level responsibility into "responsibility_statement" (MARC 245$c).
    - Put edition wording (e.g. "Zweite ... Auflage") into "edition" (MARC 250$a).
    - Put responsibility tied to the edition (e.g. "bearbeitet von Richard Schurig") into "edition_responsibility" (MARC 250$b).
    - Never include edition-responsibility text inside "responsibility_statement".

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
        "edition_responsibility": null,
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
                "year_of_publishing": "1971",
                "copyright_date": null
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

if __name__ == "__main__":
    from PIL import Image
    from app.workflows.books.tasks.assign_bib_info.helpers.llm_helpers import extract_bib_info
    from rich import print
    from pathlib import Path
    img_paths = list(Path("data/catalogul").glob("*.jpg"))
    base64_images = [encode_image(Image.open(img)) for img in img_paths]
    workflow_settings = get_workflow_settings()
    llm_api = LLMAdapter(
        OpenAI(
            base_url=workflow_settings.api_base_url,
            api_key=workflow_settings.api_key,
        )
    )
    res = extract_bib_info(llm_api, workflow_settings.api_model, get_extraction_prompt(), base64_images)
    print(res)

    
