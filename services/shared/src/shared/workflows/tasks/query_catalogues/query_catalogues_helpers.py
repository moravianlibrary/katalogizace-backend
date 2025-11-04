from PyZ3950 import zoom, asn1
import pymarc
from typing import Dict, Any, List, Optional, Union
import re
from typing import Iterable, Tuple
import logging
import codecs
from shared.models.catalogues.authority import PersonRecord
from shared.models.catalogues.z3950 import AUTAttribute
from shared.models.catalogues.quality import (
    BookRecordAssessment,
    RuleMandatoriness,
    QualityScore,
)

import Levenshtein
from shared.models.marc.records import ExistingMarcRecord
from shared.workflows.helpers.name_converter import NameConverter

logger = logging.getLogger(__name__)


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


FieldValue = Union[str, Dict[str, Any]]
RecordDict = Dict[str, Any]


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


def rda_monograph_quality_dict(record: RecordDict) -> Optional[BookRecordAssessment]:
    """
    Quality checklist for an RDA monograph (MARC21) working on a PyZ3950 'dict' record:
    {
      'leader': '...',
      'fields': [{'001': '...'}, {'245': {'ind1':'1','ind2':'0','subfields':[{'a':'...'},...] }}, ...]
    }
    """
    checks: List[Dict[str, Any]] = []

    # CONTROL
    leader: str = record.get("leader", "")
    ldr_ok = isinstance(leader, str) and len(leader) == 24  # navesti
    f001 = _first_field(record, "001")  # identifikacni cislo
    f003 = _first_field(record, "003")  # identifikator kontrolniho cisla
    f005 = _first_field(record, "005")  # Datum posledniho zpracovani
    f008 = _first_field(record, "008")  # Udaje pevne delky

    if f001 is None or f001.get("data") is None:
        logger.warning("Record missing 001 field - no identifier available")
        return None

    f020 = _first_field(
        record, "020"
    )  # Mezinarodni standardni cislo knihy ISBN + dostupnost (cena)
    f020 = _iter_fields(record, "020")

    f020_has_a = (
        any(_has_subfield(field, "a") for field in f020) if f020 else False
    )  # ISBN
    f020_has_c = (
        any(_has_subfield(field, "c") for field in f020) if f020 else False
    )  # Dostupnost
    f020_has_q = (
        any(_has_subfield(field, "q") for field in f020) if f020 else False
    )  # Zpřesnění

    checks += [
        {
            "name": "Návěští přítomné & délka 24",
            "rule": RuleMandatoriness.REQUIRED,
            "ok": ldr_ok,
            "evidence": leader,
        },
        {
            "name": "001 Kontrolní číslo",
            "rule": RuleMandatoriness.REQUIRED,
            "ok": bool(f001),
            "evidence": f001.get("data") if f001 else None,
        },
        {
            "name": "003 Identifikátor kontrolního čísla",
            "rule": RuleMandatoriness.REQUIRED,
            "ok": bool(f003),
            "evidence": f003.get("data") if f003 else None,
        },
        {
            "name": "005 Datum posledního zpracování",
            "rule": RuleMandatoriness.REQUIRED,
            "ok": bool(f005),
            "evidence": f005.get("data") if f005 else None,
        },
        {
            "name": "008 Údaje pevné délky",
            "rule": RuleMandatoriness.REQUIRED,
            "ok": bool(f008 and len(f008.get("data", "")) >= 40),
            "evidence": f008.get("data") if f008 else None,
        },
        {
            "name": "020 mezinarodni standardni cislo knihy",
            "rule": RuleMandatoriness.REQUIRED_IF_APPLICABLE,
            "ok": bool(f020),
            "evidence": [_format_field(f) for f in f020] if f020 else None,
        },
        {
            "name": "020 $a ISBN",
            "rule": RuleMandatoriness.REQUIRED_IF_APPLICABLE,
            "ok": f020_has_a,
            "evidence": [_format_field(f) for f in f020] if f020 else None,
        },
        {
            "name": "020 $c dostupnost",
            "rule": RuleMandatoriness.REQUIRED_IF_APPLICABLE,
            "ok": f020_has_c,
            "evidence": [_format_field(f) for f in f020] if f020 else None,
        },
        {
            "name": "020 $q zpřesnění",
            "rule": RuleMandatoriness.REQUIRED_IF_APPLICABLE,
            "ok": f020_has_q,
            "evidence": [_format_field(f) for f in f020] if f020 else None,
        },
    ]

    f040 = _iter_fields(
        record, "040"
    )  # Zdroj katalogizace $aBOA001$bcze$dOSA001$dABA001$erda
    f040_has_a = any(_has_subfield(field, "a") for field in f040) if f040 else False
    f040_has_b = any(_has_subfield(field, "b") for field in f040) if f040 else False
    f040_has_c = any(_has_subfield(field, "c") for field in f040) if f040 else False
    f040_has_d = any(_has_subfield(field, "d") for field in f040) if f040 else False
    f040_has_e = any(_has_subfield(field, "e") for field in f040) if f040 else False

    checks += [
        {
            "name": "040 Zdroj katalogizace (NO)",
            "rule": RuleMandatoriness.REQUIRED,
            "ok": bool(f040),
            "evidence": [_format_field(f) for f in f040] if f040 else None,
        },
        {
            "name": "040 $a Agentura zajišťující původní katalogizaci (NO)",  # typicky sigla knihovny
            "rule": RuleMandatoriness.REQUIRED,
            "ok": f040_has_a,
            "evidence": [_format_field(f) for f in f040] if f040 else None,
        },
        {
            "name": "040 $b jazyk katalogizace (NO)",
            "rule": RuleMandatoriness.REQUIRED,
            "ok": f040_has_b,
            "evidence": [_format_field(f) for f in f040] if f040 else None,
        },
        {
            "name": "040 $c Agentura převádějící záznam do strojem čitelné podoby (NO)",  # u retrokonverze zaznamu z listku
            "rule": RuleMandatoriness.REQUIRED_IF_APPLICABLE,
            "ok": f040_has_c,
            "evidence": [_format_field(f) for f in f040] if f040 else None,
        },
        {
            "name": "040 $d Agentura, která záznam modifikovala (O)",
            "rule": RuleMandatoriness.REQUIRED_IF_APPLICABLE,
            "ok": f040_has_d,
            "evidence": [_format_field(f) for f in f040] if f040 else None,
        },
        {
            "name": "040 $e Použitá pravidla popisu (NO)",
            "rule": RuleMandatoriness.REQUIRED,
            "ok": f040_has_e,
            "evidence": [_format_field(f) for f in f040] if f040 else None,
        },
    ]

    # Jazyk (008 / 041)
    lang_008 = _lang_from_008(f008)
    f041 = _iter_fields(record, "041")
    has_lang = bool(lang_008 or f041)
    checks += [
        {
            "name": "Jazyk vydani (008/35-37 or 041)",
            "rule": RuleMandatoriness.REQUIRED_IF_APPLICABLE,
            "ok": has_lang,
            "evidence": {
                "008_lang": lang_008,
                "041": [_format_field(f) for f in f041] if f041 else None,
            },
        },
    ]

    # RESPONSIBILITY (1XX)
    f100 = _first_field(record, "100")
    f110 = _first_field(record, "110")
    f111 = _first_field(record, "111")
    has_creator_1xx = bool(f100 or f110 or f111)
    checks += [
        {
            "name": "100 Hlavni zahlavi: osobni jmeno",
            "rule": RuleMandatoriness.REQUIRED_IF_APPLICABLE,
            "ok": bool(f100),
            "evidence": _format_field(f100) if bool(f100) else None,
        },
        {
            "name": "110 Hlavni zahlavi: jmeno korporace",
            "rule": RuleMandatoriness.REQUIRED_IF_APPLICABLE,
            "ok": bool(f110),
            "evidence": _format_field(f110) if bool(f110) else None,
        },
        {
            "name": "111 Hlavni zahlavi: jmeno akce",
            "rule": RuleMandatoriness.REQUIRED_IF_APPLICABLE,
            "ok": bool(f111),
            "evidence": _format_field(f111) if bool(f111) else None,
        },
    ]

    # TITLE
    f245 = _first_field(record, "245")
    checks += [
        {
            "name": "245 $a Nazev",
            "rule": RuleMandatoriness.REQUIRED,
            "ok": bool(_has_subfield(f245, "a")),
            "evidence": _format_field(f245) if f245 else None,
        },
    ]

    # RESPONSIBILITY STATEMENT (245 $c)
    f245c = _has_subfield(f245, "c")
    checks += [
        {
            "name": "245 $c Udaj o odpovědnosti",
            "rule": RuleMandatoriness.REQUIRED_IF_APPLICABLE,
            "ok": bool(f245c),
            "evidence": f245c,
        },
    ]

    # PUBLICATION (264/260)
    f264_pub = _get_264_pub(record)
    pub_ok = _has_subfields(f264_pub, ["a", "b", "c"])
    checks += [
        {
            "name": "Nakladatel (prefer 264 ind2=1) with $a $b $c",
            "rule": RuleMandatoriness.REQUIRED,
            "ok": pub_ok,
            "evidence": _format_field(f264_pub),
        },
    ]

    # RDA 336/337/338
    f336 = _iter_fields(record, "336")
    f338 = _iter_fields(record, "338")
    checks += [
        {
            "name": "336 Typ obsahu",
            "rule": RuleMandatoriness.REQUIRED,
            "ok": bool(f336),
            "evidence": _format_field(f336[0]) if f336 else None,
        },
        {
            "name": "338 Typ nosiče",
            "rule": RuleMandatoriness.REQUIRED,
            "ok": bool(f338),
            "evidence": _format_field(f338[0]) if f338 else None,
        },
    ]

    # EXTENT (300)
    f300 = _iter_fields(record, "300")
    checks += [
        {
            "name": "300 Fyzicky popis",
            "rule": RuleMandatoriness.REQUIRED,
            "ok": bool(f300),
            "evidence": _format_field(f300[0]) if f300 else None,
        },
    ]
    # --- scoring & status ---
    required = [c for c in checks if c["rule"] == RuleMandatoriness.REQUIRED]
    req_if = [
        c for c in checks if c["rule"] == RuleMandatoriness.REQUIRED_IF_APPLICABLE
    ]

    required_present = sum(c["ok"] for c in required)
    status = "pass" if required_present == len(required) else "needs_review"

    # Nudge to review if 336/337/338 are missing even when other requireds pass
    rda_block_ok = checks[-6]["ok"] and checks[-5]["ok"] and checks[-4]["ok"]
    if status == "pass" and not rda_block_ok:
        status = "needs_review"

    quality_dict = {
        "record_id": f001["data"],
        "status": status,
        "score": {
            "required_present": required_present,
            "required_total": len(required),
            "required_if_applicable_present": sum(c["ok"] for c in req_if),
            "required_if_applicable_total": len(req_if),
        },
        "checks": checks,
    }
    return BookRecordAssessment.model_validate(quality_dict)


def extract_person_info(marc: Dict[str, Any], record_source: str) -> PersonRecord:
    """
    Expected input shape (example):
    {
      "leader": "01420cz  a2200373n  4500",
      "fields": [
         {"001": "jn19990001747"},
         {"003": "CZ PrNK"},
         {"046": {"ind1":" ", "ind2":" ", "subfields":[{"f":"1812"},{"g":"1870"}]}},
         {"100": {"ind1":"1","ind2":" ", "subfields":[{"a":"Dickens, Charles,"},{"d":"1812-1870"},{"7":"jn19990001747"}]}},
         ...
      ]
    }
    """

    def iter_fields(tag: str) -> Iterable[Dict[str, Any]]:
        for f in marc.get("fields", []):
            if tag in f:
                yield f[tag]

    def first_control(tag: str) -> Optional[str]:
        for f in marc.get("fields", []):
            if tag in f and isinstance(f[tag], str):
                return f[tag]
        return None

    def all_control(tag: str) -> List[str]:
        out = []
        for f in marc.get("fields", []):
            if tag in f and isinstance(f[tag], str):
                out.append(f[tag])
        return out

    def subfields_map(field_obj: Dict[str, Any]) -> List[Tuple[str, str]]:
        """Return list of (code, value) pairs from datafield.subfields."""
        sfs = field_obj.get("subfields", [])
        pairs = []
        for item in sfs:
            if isinstance(item, dict):
                for k, v in item.items():
                    pairs.append((k, v))
        return pairs

    def get_subs(field_obj: Dict[str, Any], code: str) -> List[str]:
        return [v for (c, v) in subfields_map(field_obj) if c == code]

    rec_001 = first_control("001")
    rec_003 = first_control("003")

    other_ids: List[Dict[str, str]] = []
    for f in iter_fields("024"):
        vals_a = get_subs(f, "a")
        src = get_subs(f, "2")
        src_val = src[0] if src else None
        for v in vals_a:
            other_ids.append({"type": src_val or "unknown", "value": v})

    for f in iter_fields("035"):
        vals_a = get_subs(f, "a")
        for v in vals_a:
            other_ids.append({"type": "035", "value": v})

    authorized_name = {"a": None, "q": None, "d": None, "c": None, "0": None, "7": None}
    auth_100 = next(iter(iter_fields("100")), None)
    if auth_100:
        for code in ("a", "q", "d", "c", "0", "7"):
            vals = get_subs(auth_100, code)
            if vals:
                authorized_name[code] = vals[0]

    # ---- Dates (prefer 046) ----
    birth = death = None
    f046 = next(iter(iter_fields("046")), None)
    if f046:
        birth_subfield = get_subs(f046, "f")
        if birth_subfield:
            birth_match = re.search(year_pattern, get_subs(f046, "f")[0])
            birth = birth_match.group() if birth_match else None
        death_subfield = get_subs(f046, "g")
        if death_subfield:
            death_match = re.search(year_pattern, get_subs(f046, "g")[0])
            death = death_match.group() if death_match else None

    if not birth or not death:
        d_100 = authorized_name.get("d")
        if isinstance(d_100, str) and "-" in d_100:
            parts = d_100.split("-", 1)
            birth = birth or (parts[0].strip() or None)
            death = death or (parts[1].strip() or None)
            if birth is not None:
                birth_match = re.search(year_pattern, birth)
                birth = birth_match.group() if birth_match else None

            if death is not None:
                death_match = re.search(year_pattern, death)
                death = death_match.group() if death_match else None

    # ---- Places (370) ----
    places = {
        "birth": None,  # 370$a
        "death": None,  # 370$b
        "country": [],  # 370$c
        "residence": [],  # 370$e
        "other": [],  # 370$f
    }

    for f in iter_fields("370"):
        a = get_subs(f, "a")
        b = get_subs(f, "b")
        c = get_subs(f, "c")
        e = get_subs(f, "e")
        ff = get_subs(f, "f")

        if a and not places["birth"]:
            match = re.search(year_pattern, a[0])
            places["birth"] = match.group() if match else None
        if b and not places["death"]:
            match = re.search(year_pattern, b[0])
            places["death"] = match.group() if match else None
        places["country"].extend(c)
        places["residence"].extend(e)
        places["other"].extend(ff)

    # ---- Occupation / Field / Language / Gender ----
    occupation: List[str] = []
    for f in iter_fields("374"):
        occupation.extend(get_subs(f, "a"))

    field_of_activity: List[str] = []
    for f in iter_fields("372"):
        field_of_activity.extend(get_subs(f, "a"))

    languages: List[str] = []
    for f in iter_fields("377"):
        languages.extend(get_subs(f, "a"))

    gender: Optional[str] = None
    for f in iter_fields("375"):
        vals = get_subs(f, "a")
        if vals and not gender:
            gender = vals[0]

    def name_bundle(field_obj: Dict[str, Any]) -> Dict[str, Optional[str]]:
        return {
            "a": (get_subs(field_obj, "a") or [None])[0],
            "q": (get_subs(field_obj, "q") or [None])[0],
            "d": (get_subs(field_obj, "d") or [None])[0],
            "0": (get_subs(field_obj, "0") or [None])[0],
            "1": (get_subs(field_obj, "1") or [None])[0],
        }

    variants: List[Dict[str, Optional[str]]] = []
    for f in iter_fields("400"):
        variants.append(name_bundle(f))

    related_identities: List[Dict[str, Optional[str]]] = []
    for f in iter_fields("500"):
        related_identities.append(name_bundle(f))

    notes_bio: List[str] = []
    for f in iter_fields("678"):
        notes_bio.extend(get_subs(f, "a"))

    sources: List[str] = []
    for f in iter_fields("670"):
        a_vals = get_subs(f, "a")
        b_vals = get_subs(f, "b")
        if a_vals and b_vals:
            sources.append(f"{a_vals[0]} — {b_vals[0]}")
        elif a_vals:
            sources.extend(a_vals)
        elif b_vals:
            sources.extend(b_vals)

    external_links: List[str] = []
    for f in iter_fields("856"):
        external_links.extend(get_subs(f, "u"))

    person_record_dict: Dict[str, Any] = {
        "record_id": rec_001,
        "record_source": record_source,
        "authorized_name": {
            "a": authorized_name["a"],
            "q": authorized_name["q"],
            "d": authorized_name["d"],
            "c": authorized_name["c"],
            "0": authorized_name["0"],
            "7": authorized_name["7"],
        },
        "dates": {"birth": birth, "death": death},
        "places": places,
        "occupation": occupation,
        "field_of_activity": field_of_activity,
        "languages": languages,
        "gender": gender,
        "variants": variants,
        "related_identities": related_identities,
        "notes_bio": notes_bio,
        "sources": sources,
        "external_links": external_links,
    }
    return PersonRecord.model_validate(person_record_dict)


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
        isbn_results = search_by_isbn(connection, isbn)
        if isbn_results[0]:
            # connection.close()
            return isbn_results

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


def filter_people_records_100_a(
    records: list[dict[str, Any]],
    query: str,
    min_levenshtein_sim: float = 0.75,
    use_authorial_name: bool = True,
) -> list[dict[str, Any]]:
    passing_records = []
    for record in records:
        fields = record.get("fields", [])
        if min_levenshtein_sim <= 0.0:
            passing_records.append(record)
            continue
        for field in fields:
            if "100" in field:
                field_100 = field["100"]
                subfields = field_100.get("subfields", [])
                for subfield in subfields:
                    if "a" in subfield:
                        name_a = subfield["a"]
                        lev_sim = Levenshtein.ratio(name_a.lower(), query.lower())
                        sims = [lev_sim]
                        if use_authorial_name:
                            authorial_name = NameConverter.to_authorized_form(name_a)
                            lev_sim_authorial = Levenshtein.ratio(
                                authorial_name.lower(), query.lower()
                            )
                            sims.append(lev_sim_authorial)
                        if max(sims) >= min_levenshtein_sim:
                            passing_records.append(record)

    return passing_records


def search_for_person_AUT(
    connection: zoom.Connection, person_name: str, or_surname: bool = False
):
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
    res = connection.search(query)

    logger.info(f"Found: {len(res)} entries in the AUT catalogue")
    if len(res) > 0:
        for i in range(len(res)):
            record = res[i]
            raw_data = record.data
            raw_data = raw_data.encode("latin-1")
            record = pymarc.Record(data=raw_data)
            record_dict = record.as_dict()

            results.append(record_dict)
    return results, query_str


def search_aut_by_id(
    connection: zoom.Connection, record_id: str
) -> Optional[Dict[str, Any]]:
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
            marc_record = pymarc.Record(data=raw_data)
            record_dict = marc_record.as_dict()
            return record_dict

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
) -> Tuple[List[Dict[str, Any]], str]:
    """
    Generic search in the AUT catalogue using Z39.50 attributes.

    Supports both single and multiple attribute-value searches with AND logic.

    Args:
        queries: List of (attribute, term) tuples for multiple searches combined with AND
                 Example: [(AUTAttribute.PERSONAL_NAME, "Čapek"), (AUTAttribute.CHRONOLOGICAL_DATA, "1890")]

    Returns:
        Tuple of (list of matching records as dicts, query string used)

    Examples:
        # Multiple attributes with AND logic
        search_aut_generic(queries=[
            (AUTAttribute.PERSONAL_NAME, "Čapek"),
            (AUTAttribute.CHRONOLOGICAL_DATA, "1890")
        ])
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
        logger.info(f"Found {len(res)} entries in the AUT catalogue")
        print(res)
        if len(res) > 0:
            for i in range(len(res)):
                record = res[i]
                raw_data = record.data
                raw_data = raw_data.encode("latin-1")
                marc_record = pymarc.Record(data=raw_data)
                record_dict = marc_record.as_dict()
                results.append(record_dict)

        return results, query_str

    except Exception as e:
        logger.error(f"Error searching AUT: {e}")
        return [], query_str
    # finally:
    #     conn.close()


# conn = zoom.Connection("aleph.nkp.cz", 9991)
# conn.databaseName = "AUT"
# configure_utf8_connection(conn)
