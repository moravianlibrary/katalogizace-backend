from PyZ3950 import zoom, asn1
import pymarc
from typing import Dict, Any, List, Optional, Union, Tuple
import logging
import codecs
from shared.models.catalogues.z3950 import AUTAttribute
from shared.models.catalogues.quality import (
    BookRecordAssessment,
    RuleMandatoriness,
    QualityScore,
    QualityCheck,
)

import Levenshtein
from shared.models.marc.records import ExistingMarcRecord
from shared.workflows.helpers.name_converter import NameConverter

logger = logging.getLogger(__name__)
FieldValue = Union[str, Dict[str, Any]]
RecordDict = Dict[str, Any]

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


def configure_utf8_connection(conn: zoom.Connection):
    """
    Configure a Z39.50 connection to use UTF-8 encoding for queries.

    This is necessary to support Czech diacritics and other non-ASCII characters.
    PyZ3950 defaults to ASCII encoding, which will fail on characters like 'ě', 'š', etc.
    """
    if hasattr(conn, "_cli") and conn._cli:
        encode_ctx = conn._cli.encode_ctx
        # Set UTF-8 codec
        utf8_codec = codecs.lookup("utf-8")

        # Set codec for common string types used in Z39.50 queries
        # IA5String (tag 0x16) - often used for query strings
        encode_ctx.set_codec(asn1.IA5String, utf8_codec)
        # GeneralString (tag 0x1B)
        encode_ctx.set_codec(asn1.GeneralString, utf8_codec)
        # UTF8String (tag 0x0C)
        encode_ctx.set_codec(asn1.UTF8String, utf8_codec)
        # VisibleString (tag 0x1A)
        encode_ctx.set_codec(asn1.VisibleString, utf8_codec)
        # OCTSTRING (tag 0x04) - octet strings
        encode_ctx.set_codec(asn1.OCTSTRING, utf8_codec)


year_pattern = r"\d{4}"


def _iter_fields(rec: RecordDict, tag: str) -> List[Dict[str, Any]]:
    """Return a normalized list of field dicts for a tag."""
    out: List[Dict[str, Any]] = []
    for item in rec.get("fields", []):
        if tag in item:
            val: FieldValue = item[tag]
            if isinstance(val, str):
                # control fields (e.g., 001, 003, 005, 008)
                out.append({"tag": tag, "control": True, "data": val})
            else:
                # data field: {'ind1': ' ', 'ind2': ' ', 'subfields': [{'a':'...'}, ...]}
                d = {"tag": tag, "control": False}
                d.update(val)
                out.append(d)
    return out


def _first_field(rec: RecordDict, tag: str) -> Optional[Dict[str, Any]]:
    f = _iter_fields(rec, tag)
    return f[0] if f else None


def _has_subfield(field: Optional[Dict[str, Any]], code: str) -> Optional[str]:
    if not field or field.get("control"):
        return None
    for sf in field.get("subfields", []):
        if code in sf:
            return sf[code]
    return None


def _has_subfields(field: Optional[Dict[str, Any]], codes: List[str]) -> bool:
    return all(_has_subfield(field, c) not in (None, "") for c in codes)


def _ind(field: Optional[Dict[str, Any]], which: int) -> str:
    if not field or field.get("control"):
        return " "
    return field.get("ind1" if which == 1 else "ind2", " ")


def _format_field(field: Optional[Dict[str, Any]]) -> Optional[str]:
    if not field:
        return None
    if field.get("control"):
        return f"{field['tag']} {field.get('data', '')}"
    parts = []
    for sf in field.get("subfields", []):
        for k, v in sf.items():
            parts.append(f"${k} {v}")
    return f"{field['tag']} [{_ind(field, 1)}{_ind(field, 2)}] " + " ".join(parts)


def _lang_from_008(f008: Optional[Dict[str, Any]]) -> Optional[str]:
    if f008 and f008.get("control"):
        data = f008.get("data", "")
        if len(data) >= 38:
            return data[35:38].strip()
    return None


def _get_264_pub(rec: RecordDict) -> Optional[Dict[str, Any]]:
    # Prefer 264 with ind2 == '1', else any 264, else 260.
    pubs = [f for f in _iter_fields(rec, "264") if _ind(f, 2) == "1"]
    if pubs:
        return pubs[0]
    any_264 = _iter_fields(rec, "264")
    if any_264:
        return any_264[0]
    return _first_field(rec, "260")


def validate_control_fields(record: RecordDict) -> list[QualityCheck]:
    """
    Validate control fields of a MARC record and return a list of checks.
    """

    # CONTROL
    leader: str = record.get("leader", "")
    ldr_ok = isinstance(leader, str) and len(leader) == 24  # navesti
    f001 = _first_field(record, "001")  # identifikacni cislo
    f003 = _first_field(record, "003")  # identifikator kontrolniho cisla
    f005 = _first_field(record, "005")  # Datum posledniho zpracovani
    f008 = _first_field(record, "008")  # Udaje pevne delky

    if f001 is None or f001.get("data") is None:
        logger.warning("Record missing 001 field - no identifier available")
        return []

    checks = [
        QualityCheck(
            name="Návěští přítomné & délka 24",
            rule=RuleMandatoriness.REQUIRED,
            ok=ldr_ok,
            evidence=leader,
        ),
        QualityCheck(
            name="001 Kontrolní číslo",
            rule=RuleMandatoriness.REQUIRED,
            ok=bool(f001),
            evidence=f001.get("data") if f001 else None,
        ),
        QualityCheck(
            name="003 Identifikátor kontrolního čísla",
            rule=RuleMandatoriness.REQUIRED,
            ok=bool(f003),
            evidence=f003.get("data") if f003 else None,
        ),
        QualityCheck(
            name="005 Datum posledního zpracování",
            rule=RuleMandatoriness.REQUIRED,
            ok=bool(f005),
            evidence=f005.get("data") if f005 else None,
        ),
        QualityCheck(
            name="008 Údaje pevné délky",
            rule=RuleMandatoriness.REQUIRED,
            ok=bool(f008 and len(f008.get("data", "")) >= 40),
            evidence=f008.get("data") if f008 else None,
        ),
    ]

    return checks


def validate_isbn_fields(record: RecordDict) -> list[QualityCheck]:
    """
    Validate ISBN fields of a MARC record and return a list of checks.
    ==> 020 Mezinarodni standardni cislo knihy (ISBN)
    """

    f020 = _iter_fields(
        record, "020"
    )  # Mezinarodni standardni cislo knihy ISBN + dostupnost (cena)
    f020_has_a = (
        any(_has_subfield(field, "a") for field in f020) if f020 else False
    )  # ISBN
    f020_has_c = (
        any(_has_subfield(field, "c") for field in f020) if f020 else False
    )  # Dostupnost
    f020_has_q = (
        any(_has_subfield(field, "q") for field in f020) if f020 else False
    )  # Zpřesnění

    checks = [
        QualityCheck(
            name="020 mezinarodni standardni cislo knihy",
            rule=RuleMandatoriness.REQUIRED_IF_APPLICABLE,
            ok=bool(f020),
            evidence=[_format_field(f) for f in f020] if f020 else None,
        ),
        QualityCheck(
            name="020 $a ISBN",
            rule=RuleMandatoriness.REQUIRED_IF_APPLICABLE,
            ok=f020_has_a,
            evidence=[_format_field(f) for f in f020] if f020 else None,
        ),
        QualityCheck(
            name="020 $c dostupnost",
            rule=RuleMandatoriness.REQUIRED_IF_APPLICABLE,
            ok=f020_has_c,
            evidence=[_format_field(f) for f in f020] if f020 else None,
        ),
        QualityCheck(
            name="020 $q zpřesnění",
            rule=RuleMandatoriness.REQUIRED_IF_APPLICABLE,
            ok=f020_has_q,
            evidence=[_format_field(f) for f in f020] if f020 else None,
        ),
    ]

    return checks


def validate_cataloging_source(record: RecordDict) -> list[QualityCheck]:
    """
    Validate cataloging source fields of a MARC record and return a list of checks.
    ==> 040 Zdroj katalogizace (NO)
    """

    f040 = _iter_fields(
        record, "040"
    )  # Zdroj katalogizace $aBOA001$bcze$dOSA001$dABA001$erda
    f040_has_a = any(_has_subfield(field, "a") for field in f040) if f040 else False
    f040_has_b = any(_has_subfield(field, "b") for field in f040) if f040 else False
    f040_has_c = any(_has_subfield(field, "c") for field in f040) if f040 else False
    f040_has_d = any(_has_subfield(field, "d") for field in f040) if f040 else False
    f040_has_e = any(_has_subfield(field, "e") for field in f040) if f040 else False

    checks = [
        QualityCheck(
            name="040 Zdroj katalogizace (NO)",
            rule=RuleMandatoriness.REQUIRED,
            ok=bool(f040),
            evidence=[_format_field(f) for f in f040] if f040 else None,
        ),
        QualityCheck(
            name="040 $a Agentura zajišťující původní katalogizaci (NO)",  # typicky sigla knihovny
            rule=RuleMandatoriness.REQUIRED,
            ok=f040_has_a,
            evidence=[_format_field(f) for f in f040] if f040 else None,
        ),
        QualityCheck(
            name="040 $b jazyk katalogizace (NO)",
            rule=RuleMandatoriness.REQUIRED,
            ok=f040_has_b,
            evidence=[_format_field(f) for f in f040] if f040 else None,
        ),
        QualityCheck(
            name="040 $c Agentura převádějící záznam do strojem čitelné podoby (NO)",  # u retrokonverze zaznamu z listku
            rule=RuleMandatoriness.REQUIRED_IF_APPLICABLE,
            ok=f040_has_c,
            evidence=[_format_field(f) for f in f040] if f040 else None,
        ),
        QualityCheck(
            name="040 $d Agentura zajišťující převod do jiného formátu (NO)",
            rule=RuleMandatoriness.REQUIRED_IF_APPLICABLE,
            ok=f040_has_d,
            evidence=[_format_field(f) for f in f040] if f040 else None,
        ),
        QualityCheck(
            name="040 $e Agentura zajišťující zpracování (NO)",
            rule=RuleMandatoriness.REQUIRED_IF_APPLICABLE,
            ok=f040_has_e,
            evidence=[_format_field(f) for f in f040] if f040 else None,
        ),
    ]

    return checks


def validate_language_fields(record: RecordDict) -> list[QualityCheck]:
    """
    Validate language fields of a MARC record and return a list of checks.
    ==> 041 kod jazyka
    """

    f008 = _first_field(record, "008")
    lang_008 = _lang_from_008(f008)

    f041 = _iter_fields(record, "041")
    f041_has_a = any(_has_subfield(field, "a") for field in f041) if f041 else False

    checks = [
        QualityCheck(
            name="Jazyk záznamu v 008",
            rule=RuleMandatoriness.REQUIRED,
            ok=bool(lang_008),
            evidence=lang_008,
        ),
        QualityCheck(
            name="041 $a Kód jazyka",
            rule=RuleMandatoriness.REQUIRED_IF_APPLICABLE,
            ok=f041_has_a,
            evidence=[_format_field(f) for f in f041] if f041 else None,
        ),
    ]

    return checks


def validate_responsibility_fields(record: RecordDict) -> list[QualityCheck]:
    """
    Validate responsibility fields of a MARC record and return a list of checks.
    ==> 100, 700
    """

    f100 = _first_field(record, "100")
    # f100_has_a = _has_subfield(f100, "a") is not None

    f700 = _iter_fields(record, "700")
    f700_has_a = any(_has_subfield(field, "a") for field in f700) if f700 else False
    f110 = _first_field(record, "110")
    f111 = _first_field(record, "111")
    checks = [
        QualityCheck(
            name="100 Hlavni zahlavi: osobni jmeno",
            rule=RuleMandatoriness.REQUIRED_IF_APPLICABLE,
            ok=bool(f100),
            evidence=_format_field(f100) if bool(f100) else None,
        ),
        QualityCheck(
            name="110 Hlavni zahlavi: jmeno korporace",
            rule=RuleMandatoriness.REQUIRED_IF_APPLICABLE,
            ok=bool(f110),
            evidence=_format_field(f110) if bool(f110) else None,
        ),
        QualityCheck(
            name="111 Hlavni zahlavi: jmeno akce",
            rule=RuleMandatoriness.REQUIRED_IF_APPLICABLE,
            ok=bool(f111),
            evidence=_format_field(f111) if bool(f111) else None,
        ),
        QualityCheck(
            name="700 $a Další odpovědné osoby",
            rule=RuleMandatoriness.REQUIRED_IF_APPLICABLE,
            ok=f700_has_a,
            evidence=[_format_field(f) for f in f700] if f700 else None,
        ),
    ]

    return checks


def validate_title_fields(record: RecordDict) -> list[QualityCheck]:
    """
    Validate title fields of a MARC record and return a list of checks.
    ==> 245
    """

    f245 = _first_field(record, "245")
    f245_has_a = _has_subfield(f245, "a") is not None
    f245_has_b = _has_subfield(f245, "b") is not None

    f245_has_c = _has_subfield(f245, "c") is not None

    checks = [
        QualityCheck(
            name="245 $a Název",
            rule=RuleMandatoriness.REQUIRED,
            ok=f245_has_a,
            evidence=_format_field(f245) if f245 else None,
        ),
        QualityCheck(
            name="245 $b Remainder of title",
            rule=RuleMandatoriness.REQUIRED_IF_APPLICABLE,
            ok=f245_has_b,
            evidence=_format_field(f245) if f245 else None,
        ),
        QualityCheck(
            name="245 $c Udaj o odpovědnosti",
            rule=RuleMandatoriness.REQUIRED_IF_APPLICABLE,
            ok=f245_has_c,
            evidence=_format_field(f245) if f245 else None,
        ),
    ]

    return checks


def validate_publication_fields(record: RecordDict) -> list[QualityCheck]:
    """
    Validate publication fields of a MARC record and return a list of checks.
    ==> 260 / 264
    """

    pub_field = _get_264_pub(record)
    pub_field_tag = pub_field["tag"] if pub_field else None

    f_pub = pub_field
    f_pub_has_a = _has_subfield(f_pub, "a") is not None
    f_pub_has_b = _has_subfield(f_pub, "b") is not None
    f_pub_has_c = _has_subfield(f_pub, "c") is not None

    checks = [
        QualityCheck(
            name=f"{pub_field_tag} $a Místo vydání",
            rule=RuleMandatoriness.REQUIRED,
            ok=f_pub_has_a,
            evidence=_format_field(f_pub) if f_pub else None,
        ),
        QualityCheck(
            name=f"{pub_field_tag} $b Vydavatel",
            rule=RuleMandatoriness.REQUIRED,
            ok=f_pub_has_b,
            evidence=_format_field(f_pub) if f_pub else None,
        ),
        QualityCheck(
            name=f"{pub_field_tag} $c Rok vydání",
            rule=RuleMandatoriness.REQUIRED,
            ok=f_pub_has_c,
            evidence=_format_field(f_pub) if f_pub else None,
        ),
    ]

    return checks


def validate_content_type_fields(record: RecordDict) -> list[QualityCheck]:
    """
    Validate 336 (typ obsahu), 338 (typ nosiče) and 300 (fyzický popis) fields of a MARC record and return a list of checks.
    ==> 336, 338, 300
    """
    f336 = _iter_fields(record, "336")
    f338 = _iter_fields(record, "338")
    f300 = _iter_fields(record, "300")
    checks = [
        QualityCheck(
            name="336 Typ obsahu",
            rule=RuleMandatoriness.REQUIRED,
            ok=bool(f336),
            evidence=_format_field(f336[0]) if f336 else None,
        ),
        QualityCheck(
            name="338 Typ nosiče",
            rule=RuleMandatoriness.REQUIRED,
            ok=bool(f338),
            evidence=_format_field(f338[0]) if f338 else None,
        ),
        QualityCheck(
            name="300 Fyzicky popis",
            rule=RuleMandatoriness.REQUIRED,
            ok=bool(f300),
            evidence=_format_field(f300[0]) if f300 else None,
        ),
    ]
    return checks


def validate_edition_field(record: RecordDict) -> list[QualityCheck]:
    """
    Validate 250 (vydání) field of a MARC record and return a list of checks.
    ==> 250
    """
    f250 = _first_field(record, "250")
    f250_has_a = _has_subfield(f250, "a") is not None

    checks = [
        QualityCheck(
            name="250 Vydání",
            rule=RuleMandatoriness.REQUIRED_IF_APPLICABLE,
            ok=f250_has_a,
            evidence=_format_field(f250) if f250 else None,
        )
    ]
    return checks


def validate_series_field(record: RecordDict) -> list[QualityCheck]:
    """
    Validate 490 (udaje o edici) field of a MARC record and return a list of checks.
    ==> 490
    """
    f490 = _first_field(record, "490")
    f490_has_a = _has_subfield(f490, "a") is not None

    checks = [
        QualityCheck(
            name="490 Název řady",
            rule=RuleMandatoriness.REQUIRED_IF_APPLICABLE,
            ok=f490_has_a,
            evidence=_format_field(f490) if f490 else None,
        )
    ]
    return checks


def validate_topic_fields(record: RecordDict) -> list[QualityCheck]:
    """
    Validate topic fields of a MARC record and return a list of checks.
    ==> 650 (vecne tema), 655 (zanr / forma)
    """
    f650 = _iter_fields(record, "650")
    f650_has_a = any(_has_subfield(field, "a") for field in f650) if f650 else False

    f655 = _iter_fields(record, "655")
    f655_has_a = any(_has_subfield(field, "a") for field in f655) if f655 else False

    checks = [
        QualityCheck(
            name="650 $a Předmětové heslo",
            rule=RuleMandatoriness.REQUIRED_IF_APPLICABLE,
            ok=f650_has_a,
            evidence=[_format_field(f) for f in f650] if f650 else None,
        ),
        QualityCheck(
            name="655 $a Žánr / forma",
            rule=RuleMandatoriness.REQUIRED_IF_APPLICABLE,
            ok=f655_has_a,
            evidence=[_format_field(f) for f in f655] if f655 else None,
        ),
    ]
    return checks


def calculate_quality_score(checks: List[QualityCheck]) -> QualityScore:
    """
    Calculate overall quality score from individual checks.
    """
    total_checks = len(checks)
    if total_checks == 0:
        return QualityScore(
            required_present=0,
            required_total=0,
            required_if_applicable_present=0,
            required_if_applicable_total=0,
        )

    required = [check for check in checks if check.rule == RuleMandatoriness.REQUIRED]
    req_if = [
        check
        for check in checks
        if check.rule == RuleMandatoriness.REQUIRED_IF_APPLICABLE
    ]

    required_present = sum(check.ok for check in required)

    return QualityScore(
        required_present=required_present,
        required_total=len(required),
        required_if_applicable_present=sum(check.ok for check in req_if),
        required_if_applicable_total=len(req_if),
    )


def rda_monograph_quality_dict(record: RecordDict) -> Optional[BookRecordAssessment]:
    """
    Quality checklist for an RDA monograph (MARC21) working on a PyZ3950 'dict' record:
    {
      'leader': '...',
      'fields': [{'001': '...'}, {'245': {'ind1':'1','ind2':'0','subfields':[{'a':'...'},...] }}, ...]
    }
    """
    checks: List[QualityCheck] = []

    checks += validate_control_fields(record)
    checks += validate_isbn_fields(record)
    checks += validate_cataloging_source(record)
    checks += validate_language_fields(record)
    checks += validate_responsibility_fields(record)
    checks += validate_title_fields(record)
    checks += validate_publication_fields(record)
    checks += validate_content_type_fields(record)
    checks += validate_edition_field(record)
    checks += validate_series_field(record)
    checks += validate_topic_fields(record)

    f001 = _first_field(record, "001")
    record_id = f001["data"] if f001 else "unknown"
    quality_score = calculate_quality_score(checks)

    return BookRecordAssessment(
        record_id=record_id, checks=checks, score=quality_score, status="needs review"
    )


def _pqf_term(use, term, *, relation=None, structure=None):
    """
    Build a PQF term, handling Unicode characters safely.
    PyZ3950 may have issues with non-ASCII characters depending on the environment,
    so we transliterate them to ASCII equivalents as a fallback.
    """
    term_str = str(term)

    parts = [f"@attr 1={use}"]
    if relation is not None:
        parts.append(f"@attr 2={relation}")
    if structure is not None:
        parts.append(f"@attr 4={structure}")
    parts.append(f'"{term_str}"')
    return " ".join(parts)


def search_by_isbn(connection: zoom.Connection, isbn: str):
    """Search NKC catalog by ISBN."""
    clean_isbn = isbn.replace("-", "").replace(" ", "")

    q_isbn = _pqf_term(7, clean_isbn)  # @attr 1=7 is for ISBN
    query = zoom.Query("PQF", q_isbn)

    logger.info("PQF query (SKC by ISBN): %s", q_isbn)

    try:
        res = connection.search(query)
        logger.info(f"Found {len(res)} entries in SKC catalogue for ISBN {isbn}")

        record_quality_list = []
        record_dicts = []

        if len(res) > 0:
            for i in range(len(res)):
                record = res[i]
                raw_data = record.data
                raw_data = raw_data.encode("latin-1")
                record = pymarc.Record(data=raw_data)  # type: ignore
                record_dict = record.as_dict()
                record_dicts.append(record_dict)
                quality_assessment = rda_monograph_quality_dict(record_dict)
                record_quality_list.append(quality_assessment)

        return record_quality_list, record_dicts

    except Exception as e:
        logger.error(f"Error searching by ISBN {isbn}: {e}")
        return [], []
    # finally:
    #     connection.close()


def convert_marc_dict_to_existing_record_model(
    record_dict: dict[str, Any],
    record_id: str,
    record_assessment_score: Optional[QualityScore] = None,
) -> ExistingMarcRecord:
    rec = {}
    rec["leader"] = record_dict.get("leader", "")
    rec["record_id"] = record_id
    special_fields, normal_fields = [], []
    for field_dict in record_dict.get("fields", []):
        for tag, val in field_dict.items():
            if isinstance(val, str):
                special_fields.append({"tag": tag, "value": val})
            elif isinstance(val, dict):
                marc_subfields = [
                    {"code": k, "value": v}
                    for sf in val.get("subfields", [])
                    for k, v in sf.items()
                ]
                normal_fields.append(
                    {
                        "tag": tag,
                        "ind1": val.get("ind1", ""),
                        "ind2": val.get("ind2", ""),
                        "subfields": marc_subfields,
                    }
                )
    rec["special_fields"] = special_fields
    rec["normal_fields"] = normal_fields
    rec["record_id"] = record_id
    if record_assessment_score:
        rec["quality_assessment"] = record_assessment_score
    existing_record = ExistingMarcRecord.model_validate(rec)
    return existing_record


def search_for_existing_records(
    connection: zoom.Connection,
    title: Optional[str] = None,
    authors: Optional[list[str]] = None,
    year: Optional[int] = None,
    isbn: Optional[str] = None,
) -> list[ExistingMarcRecord]:
    # Try ISBN search first if available
    if isbn:
        logger.info(f"Searching by ISBN: {isbn}")
        records = []
        isbn_record_quality_assessment, isbn_record_dict = search_by_isbn(
            connection, isbn
        )
        for quality_assessment, record_dict in zip(
            isbn_record_quality_assessment, isbn_record_dict
        ):
            if quality_assessment and record_dict:
                existing_marc_record = convert_marc_dict_to_existing_record_model(
                    record_dict, quality_assessment.record_id, quality_assessment.score
                )
                records.append(existing_marc_record)
        return records

    query_parts = []
    if title:
        q_title = _pqf_term(4, title)
        query_parts.append(q_title)
    if authors:
        q_author = (
            _pqf_term(1003, " ".join(authors)) if authors else _pqf_term(1003, "")
        )
        query_parts.append(q_author)
    if year:
        q_year = _pqf_term(31, year or "")
        query_parts.append(q_year)

    if len(query_parts) == 3:
        query_str = f"@and @and {query_parts[0]} {query_parts[1]} {query_parts[2]}"
    elif len(query_parts) == 2:
        query_str = f"@and {query_parts[0]} {query_parts[1]}"
    elif len(query_parts) == 1:
        query_str = query_parts[0]
    else:
        logger.warning("No search criteria available")
        # connection.close()
        return []

    query = zoom.Query("PQF", query_str)
    print(query_str)
    logger.info("PQF query (SKC): %s", query_str)

    res = connection.search(query)

    logger.info(f"Found {len(res)} entries in the SKC catalogue")

    existing_records = []
    if len(res) > 0:
        for i in range(len(res)):
            record = res[i]
            raw_data = record.data
            raw_data = raw_data.encode("latin-1")
            record = pymarc.Record(data=raw_data)  # type: ignore
            record_dict = record.as_dict()
            quality_assessment = rda_monograph_quality_dict(record_dict)
            if not quality_assessment:
                continue
            if record_dict is not None and quality_assessment is not None:
                existing_marc_record = convert_marc_dict_to_existing_record_model(
                    record_dict, quality_assessment.record_id, quality_assessment.score
                )
                existing_records.append(existing_marc_record)

    return existing_records


def _strip_honorifics(name: str) -> str:
    parts = [
        p
        for p in name.replace(",", " ").split()
        if p.lower().strip(".") not in _HONORIFICS
    ]
    return " ".join(parts).strip()


def filter_people_records_100_a(
    records: list[ExistingMarcRecord],
    query: str,
    min_levenshtein_sim: float = 0.75,
    use_inverted_name: bool = True,
) -> list[ExistingMarcRecord]:
    passing_records = []
    for record in records:
        if min_levenshtein_sim <= 0.0:
            passing_records.append(record)
            continue
        for field in record.normal_fields:
            if field.tag == "100":
                for subfield in field.subfields:
                    if subfield.code == "a":
                        name_a = subfield.value
                        lev_sim = Levenshtein.ratio(name_a.lower(), query.lower())
                        sims = [lev_sim]
                        if use_inverted_name:
                            inverted_name = NameConverter.to_inverted_form(name_a)
                            lev_sim_inverted = Levenshtein.ratio(
                                inverted_name.lower(), query.lower()
                            )
                            sims.append(lev_sim_inverted)
                        if max(sims) >= min_levenshtein_sim:
                            passing_records.append(record)

    return passing_records


def search_for_person_AUT(
    connection: zoom.Connection, person_name: str, or_surname: bool = False
) -> Tuple[list[ExistingMarcRecord], str]:
    page_num = 1
    fetched_records = []
    first_page_results, query_str, total_results = search_for_person_AUT_paginated(
        connection, person_name, or_surname, page=page_num, limit=100
    )

    fetched_records.extend(first_page_results)

    while len(fetched_records) < total_results:
        page_num += 1
        if len(fetched_records) < total_results:
            next_page_results, _, _ = search_for_person_AUT_paginated(
                connection, person_name, or_surname, page=page_num, limit=100
            )
            fetched_records.extend(next_page_results)
        else:
            break
    return fetched_records, query_str


def search_for_person_AUT_paginated(
    connection: zoom.Connection,
    person_name: str,
    or_surname: bool = False,
    page: int = 1,
    limit: int = 100,
) -> Tuple[List[ExistingMarcRecord], str, int]:
    results = []
    query_str = None

    q_person_whole_name = _strip_honorifics(person_name)
    q_person_surname = person_name.split(" ")[-1]
    if or_surname:
        query_str = f'@or @attr 1=1003 "{q_person_whole_name}" @attr 1=1003 "{q_person_surname}"'
    else:
        query_str = f'@attr 1=1003 "{q_person_whole_name}"'
    query = zoom.Query(
        "PQF",
        query_str,
    )

    logger.info(query_str)
    try:
        res = connection.search(query)
        logger.info(f"Found: {len(res)} entries in the AUT catalogue")
        total_results = len(res)

        start_idx = (page - 1) * limit
        end_idx = start_idx + limit
        if start_idx >= total_results and total_results > 0:
            logger.warning(
                f"Page {page} is out of bounds (total: {total_results}, limit: {limit})"
            )
            return [], query_str, total_results
        if total_results > 0:
            for i in range(start_idx, min(end_idx, total_results)):
                record = res[i]
                raw_data = record.data
                raw_data = raw_data.encode("latin-1")
                record = pymarc.Record(data=raw_data)  # type: ignore
                record_dict = record.as_dict()
                record_id = record_dict.get("001", {}).get("data", "")
                record_model = convert_marc_dict_to_existing_record_model(
                    record_dict, record_id
                )
                results.append(record_model)
        logger.info(
            f"Returning page {page} with {len(results)} records (total: {total_results})"
        )
        return results, query_str, total_results
    except Exception as e:
        logger.error(f"Error searching AUT for person: {e}")
        return [], query_str, 0


def search_aut_by_id(
    connection: zoom.Connection, record_id: str
) -> Optional[ExistingMarcRecord]:
    q_id = _pqf_term(12, record_id)
    query = zoom.Query("PQF", q_id)

    logger.info("PQF query (AUT by ID): %s", q_id)

    try:
        res = connection.search(query)
        logger.info(
            f"Found {len(res)} authority record(s) with ID {record_id} in the AUT catalogue"
        )

        if len(res) > 0:
            record = res[0]
            raw_data = record.data
            raw_data = raw_data.encode("latin-1")
            marc_record = pymarc.Record(data=raw_data)  # type: ignore
            record_dict = marc_record.as_dict()
            record_id = record_dict.get("001", {}).get("data", "")
            record_model = convert_marc_dict_to_existing_record_model(
                record_dict, record_id
            )
            return record_model

        else:
            return None

    except Exception as e:
        print(e)
        logger.error(f"Error searching AUT by ID {record_id}: {e}")
        return None
    # finally:
    #     connection.close()


def search_aut_generic(
    connection: zoom.Connection,
    queries: Optional[List[Tuple[Union[AUTAttribute, int], str]]] = None,
    page: int = 1,
    limit: int = 100,
) -> Tuple[List[ExistingMarcRecord], str, int]:
    """
    Generic search in the AUT catalogue using Z39.50 attributes.

    Supports both single and multiple attribute-value searches with AND logic.

    Args:
        queries: List of (attribute, term) tuples for multiple searches combined with AND
                 Example: [(AUTAttribute.PERSONAL_NAME, "Čapek"), (AUTAttribute.CHRONOLOGICAL_DATA, "1890")]
        page: Page number (1-indexed)
        limit: Maximum number of records to return per page

    Returns:
        Tuple of (list of matching records, query string used, total count of results)

    Examples:
        # Multiple attributes with AND logic
        search_aut_generic(queries=[
            (AUTAttribute.PERSONAL_NAME, "Čapek"),
            (AUTAttribute.CHRONOLOGICAL_DATA, "1890")
        ], page=1, limit=20)
    """

    results = []
    query_str = ""

    if queries:
        if len(queries) == 1:
            attr, term = queries[0]
            attr_val = attr.value if isinstance(attr, AUTAttribute) else attr
            query_str = _pqf_term(attr_val, term)
        else:
            # Build nested @and structure for multiple queries
            # For 2 queries: @and query1 query2
            # For 3+ queries: @and (@and query1 query2) query3, etc.
            query_parts = []
            for attr, term in queries:
                attr_val = attr.value if isinstance(attr, AUTAttribute) else attr
                query_parts.append(_pqf_term(attr_val, term))

            if len(query_parts) == 2:
                query_str = f"@and {query_parts[0]} {query_parts[1]}"
            else:
                query_str = f"@and {query_parts[0]} {query_parts[1]}"
                for part in query_parts[2:]:
                    query_str = f"@and {query_str} {part}"
    else:
        raise ValueError(
            "Must provide either (query_term and attribute) or queries parameter"
        )

    query = zoom.Query("PQF", query_str)
    logger.info(f"PQF query (AUT generic): {query_str}")

    try:
        res = connection.search(query)
        total_results = len(res)
        logger.info(f"Found {total_results} entries in the AUT catalogue")

        start_idx = (page - 1) * limit
        end_idx = start_idx + limit

        if start_idx >= total_results and total_results > 0:
            logger.warning(
                f"Page {page} is out of bounds (total: {total_results}, limit: {limit})"
            )
            return [], query_str, total_results

        if total_results > 0:
            for i in range(start_idx, min(end_idx, total_results)):
                record = res[i]
                raw_data = record.data
                raw_data = raw_data.encode("latin-1")
                marc_record = pymarc.Record(data=raw_data)  # type: ignore
                record_dict = marc_record.as_dict()
                record_id = record_dict.get("001", {}).get("data", "")
                record_model = convert_marc_dict_to_existing_record_model(
                    record_dict, record_id
                )

                results.append(record_model)

        logger.info(
            f"Returning page {page} with {len(results)} records (total: {total_results})"
        )
        return results, query_str, total_results

    except Exception as e:
        logger.error(f"Error searching AUT: {e}")
        return [], query_str, 0
    # finally:
    #     conn.close()


conn = zoom.Connection("aleph.nkp.cz", 9991)
conn.databaseName = "AUT"
configure_utf8_connection(conn)
