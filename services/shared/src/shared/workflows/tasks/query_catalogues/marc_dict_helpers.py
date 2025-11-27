from typing import Dict, Any, List, Optional, Union
import logging


logger = logging.getLogger(__name__)
FieldValue = Union[str, Dict[str, Any]]
RecordDict = Dict[str, Any]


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
