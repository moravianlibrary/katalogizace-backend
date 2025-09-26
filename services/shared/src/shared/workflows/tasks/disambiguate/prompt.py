from shared.models.disambiguate import (
    AuthorDisambiguationOutput,
)
from shared.models.assign_bib_info import BibliographyRecord
from shared.models.query_catalogues import PersonRecord


def get_author_disambiguation_prompt(
    extracted_bib_data: BibliographyRecord, person_records_list: list[PersonRecord]
):
    authors_info_str = "".join(
        [
            person_record.model_dump_json(indent=4)
            for person_record in person_records_list
        ]
    )
    prompt = (
        f"""Find the correct author of the book among the possible ones queried from database. \n
            Bibliographic information extracted from the title page: \n {extracted_bib_data.model_dump_json(indent=4, exclude_none=True)} \n
            Use this information to find the correct match among: \n

            {authors_info_str}

            
            Ensure your response follows this schema, for each record, return a json dict specifying the given information: \n
            {AuthorDisambiguationOutput.model_json_schema()}
            """,
    )
    return prompt
