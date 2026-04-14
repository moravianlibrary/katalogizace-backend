import json
import random
import sys
import urllib.error
import urllib.request

import logging

logger = logging.getLogger(__name__)


def perform_request(server, method, params={}):
    if not params:
        request_headers, request_data = {}, None
    else:
        boundary = "{:x}".format(random.getrandbits(50 * 4))
        request_headers = {
            "Content-Type": 'multipart/form-data; boundary="{}"'.format(boundary)
        }
        request_data = []
        for name, value in params.items():
            request_data.extend(
                [
                    "--" + boundary,
                    'Content-Disposition: form-data; name="{}"'.format(name),
                    "Content-Transfer-Encoding: 8bit",
                    "Content-Type: text/plain; charset=utf-8",
                    "",
                    value,
                ]
            )
        request_data.extend(["--" + boundary + "--", ""])
        request_data = "\r\n".join(request_data).encode("utf-8")

    try:
        with urllib.request.urlopen(
            urllib.request.Request(
                url="{}/{}".format(server, method),
                headers=request_headers,
                data=request_data,
            )
        ) as request:
            return json.loads(request.read())
    except urllib.error.HTTPError as e:
        print(
            "An exception was raised during UDPipe 'process' REST request.\n"
            "The service returned the following error:\n"
            "  {}".format(e.fp.read().decode("utf-8")),
            file=sys.stderr,
        )
        raise
    except json.JSONDecodeError as e:
        print(
            "Cannot parse the JSON response of UDPipe 'process' REST request.\n"
            "  {}".format(e.msg),
            file=sys.stderr,
        )
        raise


def is_proper_noun(word: str, service_url) -> bool:
    try:
        response = process(service_url, word)
    except Exception as e:
        logger.error(f"Error processing word '{word}' for proper noun check: {e}")
        raise e

    records = parse_response(response)
    propn_present = any([record["upos"] == "PROPN" for record in records])
    return propn_present


def process(service_url, input_text: str):
    data = {
        "input": "conllu",
        "output": "conllu",
        "data": input_text,
        "model": "czech",
        "tokenizer": "",
        "tagger": "",
    }
    response = perform_request(service_url, "process", data)
    if "model" not in response or "result" not in response:
        raise ValueError("Cannot parse the UDPipe 'process' REST request response.")

    return response["result"]


def parse_response(response: str) -> list[dict[str, str]]:
    records = []
    for line in response.split("\n"):
        if line.startswith("#"):
            continue
        if not line.strip():
            continue
        parts = line.split("\t")
        if len(parts) != 10:
            continue
        record = {
            "id": parts[0],
            "form": parts[1],
            "lemma": parts[2],
            "upos": parts[3],
            "xpos": parts[4],
            "feats": parts[5],
            "head": parts[6],
            "deprel": parts[7],
            "deps": parts[8],
            "misc": parts[9],
        }
        records.append(record)
    return records


def lemmatize_text(input_text: str, service_url) -> str:
    try:
        response = process(service_url, input_text)
    except Exception as e:
        logger.error(f"Error processing text '{input_text}' for lemmatization: {e}")
        raise e
    records = parse_response(response)
    lemmatized_text = ""
    for record in records:
        if "SpaceAfter=No" in record["misc"]:
            lemmatized_text += record["lemma"]
        else:
            lemmatized_text += record["lemma"] + " "
    return lemmatized_text.strip()


def extract_names_from_string(input_text: str, service_url: str) -> list[str]:
    """
    Extracts names from input text
    e.g. "ilustroval Josef Lada a Karel Čapek" -> ["Josef Lada", "Karel Čapek"]
    """
    try:
        response = process(service_url, input_text)
    except Exception as e:
        logger.error(f"Error processing text '{input_text}' for name extraction: {e}")
        raise e
    records = parse_response(response)

    names = []
    current_name_parts = []
    allowed_adps = {"z", "von", "van", "de", "di", "da", "le", "la", "du"}

    for i, record in enumerate(records):
        upos = record["upos"]
        lemma = record["lemma"]
        feats = record["feats"].split("|")
        feats_dict = {
            feat.split("=")[0]: feat.split("=")[1] for feat in feats if "=" in feat
        }
        form = record["form"]

        # If we hit a conjunction (and) or a comma, flush the current name
        if upos == "CCONJ" or lemma == ",":
            if current_name_parts:
                names.append(" ".join(current_name_parts))
                current_name_parts = []
            continue

        # Keep proper nouns and adjectives (often part of names)
        if upos in ["PROPN", "ADJ"] or feats_dict.get("Foreign") == "Yes":
            # Skip participles acting as adjectives (e.g. "Illustrováno")
            if upos == "ADJ" and feats_dict.get("VerbForm") == "Part":
                continue

            if feats_dict.get("NameType") == "Geo":
                # e.g. "Jan Roháč z Dubé" -> add z Dubé as part of the name - no lemma
                current_name_parts.append(form)
            else:
                current_name_parts.append(lemma)
        elif upos == "ADP":
            if lemma.lower() in allowed_adps:
                current_name_parts.append(form)
        elif (
            feats_dict.get("Abbr") == "Yes"
            and i < len(records) - 2
            and records[i + 1]["upos"] == "PUNCT"
            and records[i + 2]["upos"] == "PROPN"
        ):
            current_name_parts.append(form + f"{records[i + 1]['form']}")

    if current_name_parts:
        names.append(" ".join(current_name_parts))
    return names


def normalize_name_udpipe(name: str, service_url: str) -> str:
    try:
        response = process(service_url, name)
    except Exception as e:
        logger.error(f"Error processing name '{name}' for normalization: {e}")
        raise e
    records = parse_response(response)
    normalized_name_parts = []
    for i, record in enumerate(records):
        upos = record["upos"]
        lemma = record["lemma"]
        feats = record["feats"].split("|")
        feats_dict = {
            feat.split("=")[0]: feat.split("=")[1] for feat in feats if "=" in feat
        }
        form = record["form"]

        if upos in ["PROPN"]:
            normalized_name_parts.append(lemma)
        elif (
            feats_dict.get("Abbr") == "Yes"
            and i < len(records) - 2
            and records[i + 1]["upos"] == "PUNCT"
            and records[i + 2]["upos"] == "PROPN"
        ):
            normalized_name_parts.append(form + f"{records[i + 1]['form']}")
        else:  # for other parts of speech, keep the original form
            normalized_name_parts.append(form)

    return " ".join(normalized_name_parts).strip()


def normalize_publishing_place_udpipe(place: str, service_url: str) -> str:
    """
    V Praze -> Praha
    Město Brno -> Brno
    Nový Jičín -> Nový Jičín
    """
    try:
        response = process(service_url, place)
    except Exception as e:
        logger.error(f"Error processing place '{place}' for normalization: {e}")
        raise e
    records = parse_response(response)
    normalized_place_parts = []
    for record in records:
        upos = record["upos"]
        lemma = record["lemma"]

        if upos in ["PROPN", "NOUN", "ADJ"]:
            normalized_place_parts.append(lemma)

    return " ".join(normalized_place_parts).strip()
