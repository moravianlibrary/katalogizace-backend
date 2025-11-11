from typing import Dict, Any, List, Optional, Union
import logging
from shared.models.catalogues.quality import (
    BookRecordAssessment,
    RuleMandatoriness,
    QualityScore,
    QualityCheck,
)

from .query_catalogues_helpers import search_by_isbn

from PyZ3950 import zoom
from shared.workflows.tasks.query_catalogues.marc_dict_helpers import (
    _first_field,
    _format_field,
    _has_subfield,
    _iter_fields,
    _get_264_pub,
    _lang_from_008,
)

logger = logging.getLogger(__name__)
FieldValue = Union[str, Dict[str, Any]]
RecordDict = Dict[str, Any]


logger = logging.getLogger(__name__)


def validate_isbn(SKC_connection: zoom.Connection, isbn: str) -> bool:
    """
    Validate ISBN by searching the NKC catalog.

    Makes a Z39.50 API call to the SKC catalog to verify the ISBN exists.

    Args:
        isbn: The ISBN to validate (hyphens and spaces will be cleaned)

    Returns:
        bool: True if found in catalog, False otherwise
    """
    logger.info(f"Validating ISBN via NKC catalog: {isbn}")

    try:
        result = search_by_isbn(SKC_connection, isbn)
        is_valid = bool(result)

        if is_valid:
            logger.info(f"ISBN {isbn} validated successfully via catalog")
        else:
            logger.warning(f"ISBN {isbn} not found in catalog")

        return is_valid

    except Exception as e:
        logger.error(
            f"ISBN validation failed for {isbn} with error: {e}", exc_info=True
        )
        return False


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
