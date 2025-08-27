from hatchet_sdk import Context
from pydantic import BaseModel
from typing import Optional
from shared.utils import encode_image, try_and_parse_response


class BibliographyRecord(BaseModel):
    title: Optional[str] = None
    subtitle: Optional[str] = None
    author: Optional[str] = None
    place_of_publishing: Optional[str] = None
    year_of_publishing: Optional[int] = None
    edition: Optional[str] = None
    series: Optional[str] = None
    publisher: Optional[str] = None
    translation: Optional[str] = None
    illustration: Optional[str] = None
    language: Optional[str] = None
    notes: Optional[str] = None


prompt = f"""You are an expert librarian performing book archivation and digitization. Analyze the given images from a book and extract the following information for book archivation and digitalization in JSON format:

1. **Title**: Extract the complete main title, preserving original capitalization and punctuation. 
2. **Subtitle**: Any secondary title
3. **Author**: Full name(s) as they appear, including titles. Do not add prefixes like "by" or "written by"
4. **Place of publishing**: City name only (not full address)
5. **Year of publishing**: Four-digit year only (e.g., 1971, not "©1971" or "c1971")
6. **Edition**: The edition of the book
7. **Series**: The book series.
8. **Publisher**: Official publisher name. Do not add prefixes like "nakladatel" or "nákladem"
9. **Translation**: Translator name(s) if explicitly mentioned. Same rules as author. Do not include "translated by" or similar phrases
10. **Illustration**: Illustrator name(s) if credited. Same rules as author. Do not include "illustrated by" or similar phrases
11. **Notes**: other relevant information that does not fit into any other category

TITLE SELECTION RULES:
- Choose the text block most likely to be the MAIN BOOK TITLE
- book title can be often found below series names
- Exclude series names, publication names, volume indicators
- Focus on the primary work the author created

Ensure your response follows this schema:
{BibliographyRecord.model_json_schema()}

If the given information is not present in the image, assign null value to that field. 

Do not include any explanations or additional text outside of the JSON structure
example of output structure:
{{
    "title": "O LITERÁRNÍ VÝCHOVĚ",
    "subtitle": "(sborník statí)",
    "author": "Vladimíra Dostálová",
    "place_of_publishing": "PRAHA",
    "year_of_publishing": 1971,
    "edition": null,
    "series": null,
    "publisher": "STÁTNÍ PEDAGOGICKÉ NAKLADATELSTVÍ",
    "translation": null,
    "illustration": null,
    "notes": null
}}
"""


def register(workflow, services, parents=None):
    @workflow.task(parents=parents)
    def assign_bib_info(input, ctx: Context) -> dict:
        processed_image_names = services.storage.list_book_images(
            "images", input.storage_book_uuid, "processed"
        )
        images = [
            services.storage.download_image("images", key)
            for key in processed_image_names
        ]

        base64_images = [encode_image(image) for image in images]

        completion = services.llm.chat.completions.create(
            model="qwen/qwen2.5-vl-7b",
            messages=[
                {
                    "role": "user",
                    "content": [{"type": "text", "text": prompt}]
                    + [
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/jpeg;base64,{base64_img}"
                            },
                        }
                        for base64_img in base64_images
                    ],
                },
            ],
            temperature=1.0,
        )
        print(completion.choices[0].message.content)
        try:
            response = try_and_parse_response(completion.choices[0].message.content)
        except ValueError as e:
            print(e)
            return {"result": f"failed, {e}"}

        return {"result": response}

    return assign_bib_info
