from typing import Dict, Any, List, Optional, Union
import logging
import codecs
from PyZ3950 import zoom, asn1


logger = logging.getLogger(__name__)
FieldValue = Union[str, Dict[str, Any]]
RecordDict = Dict[str, Any]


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


def _pqf_term(
    use,
    term,
    *,
    relation: Optional[int] = None,
    structure: Optional[int] = None,
    truncation=None,
):
    """
    Build a PQF term.

    aleph documentation: https://aleph.nkp.cz/web/Z39_NK_cze.htm

    Relation

      Hodnota Popis
      -----   ---------------
        3     Equal (Je rovno)

    Structure

      Hodnota Popis
      -----   ---------------
        1     Phrase (Slovní spojení) - systém zpracuje s použitím blízkosti slov
        2     Word (Slovo) - MUSÍ být zadáno pouze jediné slovo
        6     Word list (Seznam slov) - více slov, systém zpracuje operátorem AND

    Truncation

      Hodnota Popis
      -----   ---------------
        1     Right truncation (Pravostranné zkrácení)
                je-li Structure=6, pak se pravostranně krátí každé slovo
        2     Left truncation (Levostranné zkrácení)
        100     Do not truncate (Nezkracovat)

    """
    term_str = str(term)

    parts = [f"@attr 1={use}"]  # Use attribute (Title, Author, etc.)

    if relation is not None:
        parts.append(f"@attr 2={relation}")

    if structure is not None:
        parts.append(f"@attr 4={structure}")

    if truncation is not None:
        parts.append(f"@attr 5={truncation}")

    parts.append(f'"{term_str}"')
    return " ".join(parts)


def build_pqf_title_query(
    title: str, structure: Optional[int] = None, truncation: Optional[int] = None
) -> Optional[str]:
    clean_title = (
        title.replace(".", " ").replace(",", " ").replace(":", " ").replace(";", " ")
    )
    words = [w for w in clean_title.split() if len(w) > 2]

    if not words:
        # fallback for very short titles (e.g., "It") where filtering removed all words
        q_title = _pqf_term(4, title, structure=structure, truncation=truncation)
        return q_title

    terms = [
        _pqf_term(4, word, structure=structure, truncation=truncation) for word in words
    ]

    while len(terms) > 1:
        new_terms = []
        for i in range(0, len(terms), 2):
            if i + 1 < len(terms):
                new_terms.append(f"@and {terms[i]} {terms[i + 1]}")
            else:
                new_terms.append(terms[i])
        terms = new_terms

    return terms[0]


def build_pqf_author_query(
    authors: list[str],
    use_attribute: int = 1004,
    structure: Optional[int] = None,
    truncation: Optional[int] = None,
) -> Optional[str]:
    full_str = " ".join(authors).replace(",", " ").replace(".", " ")
    words = [w for w in full_str.split() if len(w) > 1]

    if not words:
        return None

    # Build balanced binary tree structure for PQF query
    terms = [
        _pqf_term(use_attribute, word, structure=structure, truncation=truncation)
        for word in words
    ]

    while len(terms) > 1:
        new_terms = []
        for i in range(0, len(terms), 2):
            if i + 1 < len(terms):
                new_terms.append(f"@and {terms[i]} {terms[i + 1]}")
            else:
                new_terms.append(terms[i])
        terms = new_terms

    return terms[0]
