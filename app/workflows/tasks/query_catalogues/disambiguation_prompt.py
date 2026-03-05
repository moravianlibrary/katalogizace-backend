from app.schemas.catalogues.disambiguate import (
    PersonDisambiguationOutput,
)
from app.schemas.domain.bibliography_extraction import BibliographyRecord
from app.schemas.catalogues.authority import PersonRecord
from app.schemas.catalogues.authority import Role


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
    prompt = f"""Najděte správnou osobu odpovědnou za vytvoření knihy mezi možnými kandidáty dotázanými z databáze. \n
            Role osoby při tvorbě této knihy jsou: {", ".join([role.name for role in roles])}
            Bibliografické informace získané z titulní stránky: \n {extracted_bib_data.model_dump_json(indent=4, exclude_none=True)} \n"

            Použijte tyto informace k nalezení správné shody mezi: \n
            {person_info_str}
            Dále pro každý záznam klasifikujte typ prvního indikátoru MARC pole 100:
            1. indikátor = Typ prvku osobního jmenného vstupu
            0 	křestní jméno
            1 	příjmení
            3 	rodinné jméno

            Zdůvodněte svůj výběr na základě shody jména, role, data narození/úmrtí a dalších relevantních informací. Pro zdůvodnění (reasoning) použijte češtinu.\n Volbu indikátoru ve zdůvodnění neuvádějte. \n
            Zajistěte, aby vaše odpověď dodržovala toto schéma, pro každý záznam vraťte json slovník specifikující dané informace: \n
            {PersonDisambiguationOutput.model_json_schema()}
            """
    return prompt
