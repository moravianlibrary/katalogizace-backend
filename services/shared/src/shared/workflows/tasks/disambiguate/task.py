from hatchet_sdk import Context
from datetime import timedelta
import os
from shared.utils import try_and_parse_response
import logging
from shared.models.query_catalogues import QueryCataloguesOutput
from shared.models.assign_bib_info import AssignBibInfoOutput
from shared.models.disambiguate import (
    AuthorDisambiguationOutput,
    DisambiguationTaskOutput,
)

logger = logging.getLogger(__name__)

extracted_json = """
{
  "title": "MLADÍ HRDINOVÉ",
  "subtitle": "Román pro mládež",
  "author": "F. H. ŠUBERT",
  "place_of_publishing": "PRAHA",
  "year_of_publishing": 1945,
  "edition": null,
  "series": null,
  "publisher": "Karel Chromovský",
  "translation": null,
  "illustration": null,
  "notes": "Imprint reads: 'Nakladatel Karel Chromovský, Praha XII.'"
}


"""

info = """
{'record_id': {'001': 'xx0327749', '003': 'CZ PrNK'},
 'other_ids': [{'type': 'wikidata', 'value': 'Q104626280'}],
 'authorized_name': {'a': 'Šubert, Gaston,',
  'q': None,
  'd': '1931-2008',
  'c': None,
  '0': None,
  '7': 'xx0327749'},
 'dates': {'birth': '1931', 'death': '2008'},
 'places': {'birth': 'Praha, Česko',
  'death': 'Praha, Česko',
  'country': ['Česko'],
  'residence': [],
  'other': []},
 'occupation': ['herci', 'loutkoherci', 'divadelní inspicienti'],
 'field_of_activity': ['divadlo',
  'herectví',
  'loutkoherectví',
  'divadelní profese',
  'herecké rekvizity'],
 'languages': ['cze'],
 'gender': 'muž',
 'variants': [],
 'related_identities': [],
 'notes_bio': ['Narozen 12. 10. 1931 v Praze, zemřel 22. 11. 2008 tamtéž. Herec, loutkoherec, asistent režie, inspicient a rekvizitář.'],
 'sources': ['luc: Gaston Šubert. Divadelní noviny, 6. 1. 2009, 18(1), s. 15 — autoritní forma, data, biografické údaje',
  'www(Česko-Slovenská filmová databáze), cit. 10. 1. 2025 — biografické údaje'],
 'external_links': []}

 {'record_id': {'001': 'xx0248805', '003': 'CZ PrNK'},
 'other_ids': [],
 'authorized_name': {'a': 'Šubert, Daniel',
  'q': None,
  'd': None,
  'c': None,
  '0': None,
  '7': 'xx0248805'},
 'dates': {'birth': None, 'death': None},
 'places': {'birth': None,
  'death': None,
  'country': ['Česko'],
  'residence': [],
  'other': []},
 'occupation': ['fyzioterapeuti'],
 'field_of_activity': ['fyzioterapie'],
 'languages': ['cze'],
 'gender': 'muž',
 'variants': [],
 'related_identities': [],
 'notes_bio': ['Bc., fyzioterapeut (Rehabilitační ústav Kladruby).'],
 'sources': ['Šubert, D.: Výkonová indukční stimulace v léčbě algických stavů muskuloskeletálního aparátu - pilotní studie. Rehabilitace a fyzikální lékařství, 2016, roč. 23, č. 4, s. 195-200. — pracoviště',
  'www(Rehabilitační ústav Kladruby), cit. 10. 6. 2020 — jméno',
  'www(Theses.cz), cit. 10. 6. 2020 — titul a rok získání Bc., specializace'],
 'external_links': []}

 {'record_id': {'001': 'jk01131608', '003': 'CZ PrNK'},
 'other_ids': [],
 'authorized_name': {'a': 'Šubert, František H.,',
  'q': None,
  'd': '1895-1946',
  'c': None,
  '0': None,
  '7': 'jk01131608'},
 'dates': {'birth': '1895', 'death': '1946'},
 'places': {'birth': 'Praha, Česko',
  'death': 'Praha, Česko',
  'country': ['Česko'],
  'residence': [],
  'other': []},
 'occupation': ['spisovatelé'],
 'field_of_activity': ['literatura pro děti a mládež',
  'detektivní literatura',
  'dobrodružná literatura'],
 'languages': ['cze'],
 'gender': 'muž',
 'variants': [],
 'related_identities': [{'a': 'Fleming, Hugh,',
   'q': None,
   'd': '1895-1946',
   '0': None,
   '1': None},
  {'a': 'Nelson, Henry,', 'q': None, 'd': '1895-1946', '0': None, '1': None}],
 'notes_bio': ['Narozen 1895 v Praze, zemřel 27.9.1946 tamtéž. Detektivky a dobrodružné příběhy pro dospělé, literatura pro mládež s přírodní tematikou.'],
 'sources': ['PNP-LA',
  'Slovník českých autorů knih pro chlapce — upřesnění publikačních údajů, ověření dat'],
 'external_links': []}

 {'record_id': {'001': 'mzk2011649738', '003': 'CZ PrNK'},
 'other_ids': [],
 'authorized_name': {'a': 'Schubert, Jan,',
  'q': None,
  'd': '1893-1976',
  'c': None,
  '0': None,
  '7': 'mzk2011649738'},
 'dates': {'birth': '1893', 'death': '1976'},
 'places': {'birth': None,
  'death': None,
  'country': ['Česko'],
  'residence': [],
  'other': []},
 'occupation': [],
 'field_of_activity': [],
 'languages': [],
 'gender': None,
 'variants': [{'a': 'Šubert, Jan Francevič,',
   'q': None,
   'd': '1893-1976',
   '0': 'o',
   '1': None}],
 'related_identities': [],
 'notes_bio': ['Narozen 28. 3. 1893 v Praze, zemřel 8. 8. 1976 v Moskvě. Fagotista, hudební editor a hudební pedagog, též autor školy hry na fagot. Od roku 1913 působil v Rusku.'],
 'sources': ['Milde, L.: Koncert No. 2. dlja fagota i fortepiano (editor J. Schubert) — autoritní forma',
  'RSL, cit. 15. 7. 2011 — odkaz viz',
  'www(Slovari i ènciklopedii na Akademike, cit. 15. 7. 2011) — biografické údaje'],
 'external_links': []}
"""

# services = Services()
# completion = services.llm.chat.completions.create(
#     model="qwen/qwen2.5-vl-7b",
#     messages=[
#         {
#             "role": "user",
#             "content": [
#                 {
#                     "type": "text",
#                     "text": f"""Find the correct author of the bool among the possible ones queried from database. \n
#                      Bibliographic information extracted from the title page: {extracted_json} \n
#                      Use this information to find the correct match among:

#                      {info}
#                      """,
#                 }
#             ],
#         }
#     ],
#     temperature=0.4,
# )

# print(completion.choices[0].message.content)


def register(workflow, services, parents=None):
    @workflow.task(parents=parents, execution_timeout=timedelta(minutes=2))
    def disambiguate(input, ctx: Context) -> dict:
        query_catalogues_task_output = ctx.task_output(parents[0])
        query_catalogues_task_output: QueryCataloguesOutput = (
            QueryCataloguesOutput.model_validate(query_catalogues_task_output)
        )
        assign_bib_info_task_output = ctx.task_output(parents[1])
        assign_bib_info_task_output: AssignBibInfoOutput = (
            AssignBibInfoOutput.model_validate(assign_bib_info_task_output)
        )

        extracted_bib_data = assign_bib_info_task_output.result
        possible_author_info = query_catalogues_task_output.author_records

        result = None
        candidates = []
        if len(possible_author_info) == 0:
            return {"result": None}

        if extracted_bib_data.year_of_publishing is not None:
            for author_record in possible_author_info:
                birth = author_record.dates.birth
                death = author_record.dates.death
                author_has_dates = birth is not None and death is not None
                if not author_has_dates:
                    candidates.append(author_record)
                    continue

                publishing_date = int(extracted_bib_data.year_of_publishing)
                if (publishing_date > int(birth) + 10) and (
                    publishing_date <= int(death)
                ):
                    candidates.append(author_record)

        authors_info_str = "".join(
            [author_record.model_dump_json(indent=4) for author_record in candidates]
        )
        logger.info(
            f"{input.storage_book_uuid} has {len(candidates)} candidates for author disambiguation"
        )

        print(candidates)
        completion = services.llm_api.chat.completions.create(
            model=os.getenv("API_MODEL", "gpt-oss-120b"),
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": f"""Find the correct author of the book among the possible ones queried from database. \n
                            Bibliographic information extracted from the title page: \n {extracted_bib_data.model_dump_json(indent=4, exclude_none=True)} \n
                            Use this information to find the correct match among: \n

                            {authors_info_str}

                            
                            Ensure your response follows this schema, for each record, return a json dict specifying the given information: \n
                            {AuthorDisambiguationOutput.model_json_schema()}
                            """,
                        }
                    ],
                }
            ],
            temperature=0.4,
        )
        result = completion.choices[0].message.content
        result_dict = try_and_parse_response(result)
        author_assessments = AuthorDisambiguationOutput.model_validate(result_dict)
        task_output = DisambiguationTaskOutput(
            result=author_assessments,
            status="Task finished successfully",
        )
        print(task_output)

        return task_output

    return disambiguate
