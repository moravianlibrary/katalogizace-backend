from shared.models.catalogues.disambiguate import (
    PersonDisambiguationOutput,
)
from shared.models.domain.bibliography_extraction import BibliographyRecord
from shared.models.catalogues.authority import PersonRecord
from shared.models.catalogues.authority import Role


def get_person_disambiguation_prompt(
    extracted_bib_data: BibliographyRecord,
    person_records_list: list[PersonRecord],
    roles: list[Role],
):
    person_info_str = "".join(
        [
            person_record.model_dump_json(indent=4)
            for person_record in person_records_list
        ]
    )
    prompt = f"""Find the correct person responsible for creation of the book among the possible ones queried from database. \n
            The roles of the person in the creation of this book are: {", ".join([role.name for role in roles])}
            Bibliographic information extracted from the title page: \n {extracted_bib_data.model_dump_json(indent=4, exclude_none=True)} \n


            Use this information to find the correct match among: \n

            {person_info_str}

            Furthermore, for each record classify the type of the first MARC field 100 indicator:

            1st Indicator = Type of personal name entry element
            0 	Forename
            1 	Surname
            3 	Family name

            
            Ensure your response follows this schema, for each record, return a json dict specifying the given information: \n
            {PersonDisambiguationOutput.model_json_schema()}
            """

    return prompt
