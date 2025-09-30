from typing import Dict, Any, Union, List
import logging
from viapy.api import ViafAPI
from typing import Optional
from shared.models.query_catalogues import (
    PersonRecord,
    ViafPersonRecord,
    AuthorizedName,
    LifeDates,
)

viaf = ViafAPI()
logger = logging.getLogger(__name__)

FieldValue = Union[str, Dict[str, Any]]
RecordDict = Dict[str, Any]


year_pattern = r"\d{4}"


def search_viaf_for_person(person_name: str) -> tuple[list[ViafPersonRecord], str]:
    logger.info(f"Searching VIAF for person: {person_name}")

    clean_name = _strip_honorifics(person_name)

    try:
        results = viaf.find_person(clean_name)

        if not results:
            logger.info("No results returned from VIAF")
            return [], f"VIAF API search for '{clean_name}' - no results"

        raw_person_records = []
        for result in results:
            try:
                record_data = result.get("recordData", {})
                viaf_cluster = record_data.get("VIAFCluster", {})

                if viaf_cluster.get("nameType") != "Personal":
                    continue

                person_record = parse_viaf_record(viaf_cluster)
                if person_record:
                    raw_person_records.append(person_record)

            except Exception as e:
                logger.warning(f"Error processing VIAF result: {e}")
                continue

        query_description = f"VIAF API search for '{clean_name}'"
        logger.info(f"Found {len(raw_person_records)} person records in VIAF")

        return raw_person_records, query_description

    except Exception as e:
        logger.error(f"VIAF search failed: {e}")
        return [], f"VIAF search failed for '{clean_name}'"


def parse_viaf_record(viaf_cluster: dict) -> Optional[ViafPersonRecord]:
    try:
        viaf_id = viaf_cluster.get("viafID")
        birth_date = viaf_cluster.get("birthDate")
        death_date = viaf_cluster.get("deathDate")
        catalogue_ids = _extract_catalogue_ids_from_viaf(viaf_cluster)

        main_headings = viaf_cluster.get("mainHeadings", {})
        main_headings_el = main_headings.get("mainHeadingEl", [])

        if isinstance(main_headings_el, list) and len(main_headings_el) > 0:
            datafield = main_headings_el[0].get("datafield", {})
        elif isinstance(main_headings_el, dict):
            datafield = main_headings_el.get("datafield", {})
        else:
            datafield = {}

        subfields = datafield.get("subfield", [])
        authorized_name = {}

        def extract_subfield_data(sf_data):
            """Helper to extract code/content from various subfield formats"""
            if isinstance(sf_data, dict):
                if "code" in sf_data and "content" in sf_data:
                    return sf_data.get("code"), sf_data.get("content")
                elif len(sf_data) == 1:
                    code, content = next(iter(sf_data.items()))
                    return code, content
            return None, None

        if isinstance(subfields, list):
            for subfield in subfields:
                code, content = extract_subfield_data(subfield)
                if code and content:
                    if code == "a":  # Main name
                        authorized_name["a"] = content
                    elif code == "d":  # Dates
                        authorized_name["d"] = content
                    elif code == "q":  # Fuller form of name
                        authorized_name["q"] = content
                    elif code == "c":  # Titles/designations
                        authorized_name["c"] = content
        elif isinstance(subfields, dict):
            code, content = extract_subfield_data(subfields)
            if code == "a":
                authorized_name["a"] = content
            elif code == "d":
                authorized_name["d"] = content
            elif code == "q":
                authorized_name["q"] = content
            elif code == "c":
                authorized_name["c"] = content

        authorized_name = AuthorizedName.model_validate(authorized_name)
        viaf_person_record = ViafPersonRecord(
            viaf_record_id=str(viaf_id),
            authority_ids=catalogue_ids,
            authorized_name=authorized_name,
            dates=(
                LifeDates(
                    birth=str(birth_date) if birth_date else None,
                    death=str(death_date) if death_date else None,
                )
            ),
        )
        return viaf_person_record
    except Exception as e:
        logger.error(f"Error converting VIAF record: {e}")
        return None


def _extract_catalogue_ids_from_viaf(viaf_cluster: dict) -> Dict[str, str]:
    """
    Extract all catalogue IDs from different sources in the VIAF cluster
    """
    catalogue_ids = []

    def add_source_id(sources_dict):
        """Helper to extract and add source ID from sources dict"""
        sources_list = []
        if isinstance(sources_dict, dict):
            sources_list = [sources_dict]
        elif isinstance(sources_dict, list):
            sources_list = sources_dict
        else:
            return

        for source in sources_list:
            if isinstance(source, dict):
                source_name = source.get("s", "")
                source_id = source.get("sid", "")
                if source_name and source_id:
                    source_name = str(source_name)
                    source_id = str(source_id)
                    if "|" in source_id:
                        _, actual_id = source_id.split("|", 1)
                        catalogue_ids.append({"type": source_name, "value": actual_id})
                    else:
                        catalogue_ids.append({"type": source_name, "value": source_id})

    main_headings = viaf_cluster.get("mainHeadings", {})
    main_heading_el = main_headings.get("mainHeadingEl", [])

    if isinstance(main_heading_el, list):
        for heading in main_heading_el:
            if isinstance(heading, dict) and "sources" in heading:
                add_source_id(heading["sources"])
    elif isinstance(main_heading_el, dict) and "sources" in main_heading_el:
        add_source_id(main_heading_el["sources"])

    unique_ids_dict = dict()
    seen = set()
    for cat_id in catalogue_ids:
        cat_type = str(cat_id.get("type", ""))
        cat_value = str(cat_id.get("value", ""))
        key = (cat_type, cat_value)
        if key not in seen and cat_type and cat_value:
            seen.add(key)
            unique_ids_dict[cat_type] = cat_value

    if unique_ids_dict:
        logger.info(f"Extracted {len(unique_ids_dict)} catalogue IDs from VIAF")

    return unique_ids_dict


# def _extract_works_from_viaf(viaf_cluster: dict) -> List[str]:
#     """
#     Extract known works/titles from VIAF cluster data
#     """
#     works = []

#     # Method 1: Extract from titles/work field
#     titles = viaf_cluster.get("titles", {})
#     if "work" in titles:
#         work_data = titles["work"]
#         if isinstance(work_data, list):
#             for work in work_data:
#                 if isinstance(work, dict) and "title" in work:
#                     title = work["title"]
#                     if isinstance(title, str):
#                         works.append(title)
#                 elif isinstance(work, str):
#                     works.append(work)
#         elif isinstance(work_data, dict) and "title" in work_data:
#             title = work_data["title"]
#             if isinstance(title, str):
#                 works.append(title)
#         elif isinstance(work_data, str):
#             works.append(work_data)

#     # Method 2: Extract from x500s (related headings that might include works)
#     x500s = viaf_cluster.get("x500s", {})
#     if "x500" in x500s:
#         x500_data = x500s["x500"]
#         if isinstance(x500_data, list):
#             for x500 in x500_data:
#                 if isinstance(x500, dict):
#                     # Look for work titles in x500 datafields
#                     datafield = x500.get("datafield", {})
#                     if isinstance(datafield, dict):
#                         # Check the tag to see if it's work-related (630 is for uniform titles/works)
#                         tag = datafield.get("tag", "")
#                         if tag in ["630", "130"]:  # These are typically work/title tags
#                             subfields = datafield.get("subfield", [])
#                             title_parts = []
#                             if isinstance(subfields, list):
#                                 for sf in subfields:
#                                     if isinstance(sf, dict):
#                                         for code, content in sf.items():
#                                             if code == "a" and isinstance(
#                                                 content, str
#                                             ):  # Main title
#                                                 title_parts.append(content)
#                                             elif code == "p" and isinstance(
#                                                 content, str
#                                             ):  # Part title
#                                                 title_parts.append(content)

#                             if title_parts:
#                                 works.append(" — ".join(title_parts))
#         elif isinstance(x500_data, dict):
#             # Handle single x500 entry
#             datafield = x500_data.get("datafield", {})
#             if isinstance(datafield, dict):
#                 tag = datafield.get("tag", "")
#                 if tag in ["630", "130"]:
#                     subfields = datafield.get("subfield", [])
#                     title_parts = []
#                     if isinstance(subfields, list):
#                         for sf in subfields:
#                             if isinstance(sf, dict):
#                                 for code, content in sf.items():
#                                     if code in ["a", "p"] and isinstance(content, str):
#                                         title_parts.append(content)

#                     if title_parts:
#                         works.append(" — ".join(title_parts))

#     unique_works = []
#     seen = set()
#     for work in works:
#         if work is None:
#             continue

#         if not isinstance(work, str):
#             try:
#                 work_str = str(work)
#             except Exception:
#                 continue
#         else:
#             work_str = work

#         if work_str and work_str.strip() and work_str not in seen:
#             seen.add(work_str)
#             unique_works.append(work_str.strip())

#     if unique_works:
#         logger.info(
#             f"Extracted {len(unique_works)} known works from VIAF: {unique_works[:3]}..."
#         )

#     return unique_works


# def _convert_viaf_to_person_record(viaf_cluster: dict) -> Optional[dict]:
#     """
#     Convert VIAF cluster data directly to PersonRecord-compatible format
#     """
#     try:
#         viaf_id = viaf_cluster.get("viafID")
#         birth_date = viaf_cluster.get("birthDate")
#         death_date = viaf_cluster.get("deathDate")

#         catalogue_ids = _extract_catalogue_ids_from_viaf(viaf_cluster)

#         known_works = _extract_works_from_viaf(viaf_cluster)

#         # Extract main heading (authorized name)
#         main_headings = viaf_cluster.get("mainHeadings", {})
#         main_heading_el = main_headings.get("mainHeadingEl", [])
#         logger.debug(f"Main heading element: {main_heading_el}")

#         # mainHeadingEl is a list of elements, take the first one
#         authorized_name = {}
#         if isinstance(main_heading_el, list) and len(main_heading_el) > 0:
#             datafield = main_heading_el[0].get("datafield", {})
#         elif isinstance(main_heading_el, dict):
#             datafield = main_heading_el.get("datafield", {})
#         else:
#             datafield = {}

#         subfields = datafield.get("subfield", [])

#         def extract_subfield_data(sf_data):
#             """Helper to extract code/content from various subfield formats"""
#             if isinstance(sf_data, dict):
#                 # Handle direct dict format: {'code': 'a', 'content': 'Name'}
#                 if "code" in sf_data and "content" in sf_data:
#                     return sf_data.get("code"), sf_data.get("content")
#                 # Handle dict with single key-value: {'a': 'Name'}
#                 elif len(sf_data) == 1:
#                     code, content = next(iter(sf_data.items()))
#                     return code, content
#             return None, None

#         if isinstance(subfields, list):
#             for subfield in subfields:
#                 code, content = extract_subfield_data(subfield)
#                 if code and content:
#                     if code == "a":  # Main name
#                         authorized_name["a"] = content
#                     elif code == "d":  # Dates
#                         authorized_name["d"] = content
#                     elif code == "q":  # Fuller form of name
#                         authorized_name["q"] = content
#                     elif code == "c":  # Titles/designations
#                         authorized_name["c"] = content
#         elif isinstance(subfields, dict):
#             code, content = extract_subfield_data(subfields)
#             if code == "a":
#                 authorized_name["a"] = content

#         if viaf_id:
#             authorized_name["0"] = f"http://viaf.org/viaf/{viaf_id}"

#         variants = []
#         x400s = viaf_cluster.get("x400s", {})
#         if "x400" in x400s:
#             x400_data = x400s["x400"]
#             if not isinstance(x400_data, list):
#                 x400_data = [x400_data]

#             for variant in x400_data:
#                 variant_datafield = variant.get("datafield", {})
#                 variant_subfields = variant_datafield.get("subfield", [])

#                 variant_name = {}
#                 if isinstance(variant_subfields, list):
#                     for sf in variant_subfields:
#                         code, content = extract_subfield_data(sf)
#                         if code and content:
#                             if code == "a":
#                                 variant_name["a"] = content
#                             elif code == "d":
#                                 variant_name["d"] = content
#                             elif code == "q":
#                                 variant_name["q"] = content
#                 elif isinstance(variant_subfields, dict):
#                     code, content = extract_subfield_data(variant_subfields)
#                     if code == "a":
#                         variant_name["a"] = content

#                 if variant_name:
#                     variants.append(variant_name)

#         # Extract countries - handle both string and dict formats
#         countries_data = viaf_cluster.get("countries", {}).get("data", [])
#         countries = []
#         if isinstance(countries_data, str):
#             countries = [countries_data]
#         elif isinstance(countries_data, list):
#             for country_item in countries_data:
#                 if isinstance(country_item, str):
#                     countries.append(country_item)
#                 elif isinstance(country_item, dict) and "text" in country_item:
#                     countries.append(country_item["text"])
#         elif isinstance(countries_data, dict) and "text" in countries_data:
#             countries = [countries_data["text"]]

#         # Extract occupation - handle both string and dict formats
#         occupation_data = viaf_cluster.get("occupation", {}).get("data", [])
#         occupation = []
#         if isinstance(occupation_data, str):
#             occupation = [occupation_data]
#         elif isinstance(occupation_data, list):
#             for occupation_item in occupation_data:
#                 if isinstance(occupation_item, str):
#                     occupation.append(occupation_item)
#                 elif isinstance(occupation_item, dict) and "text" in occupation_item:
#                     occupation.append(occupation_item["text"])
#         elif isinstance(occupation_data, dict) and "text" in occupation_data:
#             occupation = [occupation_data["text"]]

#         person_record_dict = {
#             "viaf_record_id": str(viaf_id) if viaf_id else "",
#             "authority_ids": catalogue_ids,
#             "authorized_name": authorized_name,
#             "dates": {
#                 "birth": str(birth_date) if birth_date else None,
#                 "death": str(death_date) if death_date else None,
#             },
#             "places": {"country": countries},
#             "occupation": occupation,
#             "known_works": known_works,
#             "variants": variants,
#             "external_links": [f"http://viaf.org/viaf/{viaf_id}"] if viaf_id else [],
#         }

#         person_record = PersonRecord.model_validate(person_record_dict)
#         return person_record

#     except Exception as e:
#         logger.error(f"Error converting VIAF record: {e}")
#         return None


_HONORIFICS = {
    "dr.",
    "doc.",
    "mgr.",
    "ing.",
    "prof.",
    "phdr.",
    "ph.d.",
    "thdr.",
    "rndr.",
}


def _strip_honorifics(name: str) -> str:
    parts = [
        p
        for p in name.replace(",", " ").split()
        if p.lower().strip(".") not in _HONORIFICS
    ]
    return " ".join(parts).strip()
