from shared.models.disambiguate import (
    AuthorDisambiguationOutput,
)
from shared.models.assign_bib_info import BibliographyRecord
from shared.models.query_catalogues import AuthorRecord


def get_author_disambiguation_prompt(
    extracted_bib_data: BibliographyRecord, author_records_list: list[AuthorRecord]
):
    authors_info_str = "".join(
        [
            author_record.model_dump_json(indent=4)
            for author_record in author_records_list
        ]
    )
    prompt = f"""Find the correct author of the book among the possible ones queried from database. \n
            Bibliographic information extracted from the title page: \n {extracted_bib_data.model_dump_json(indent=4, exclude_none=True)} \n


            Use this information to find the correct match among: \n

            {authors_info_str}

            Furthermore, for each record classify the type of the first MARC field 100 indicator:

            1st Indicator = Type of personal name entry element
            0 	Forename
            1 	Surname
            3 	Family name

            
            Ensure your response follows this schema, for each record, return a json dict specifying the given information: \n
            {AuthorDisambiguationOutput.model_json_schema()}
            """

    return prompt
