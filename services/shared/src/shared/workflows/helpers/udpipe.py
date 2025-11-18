import json
import random
import sys
import urllib.error
import urllib.request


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
    response = process(service_url, word)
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
    response = process(service_url, input_text)
    records = parse_response(response)
    lemmatized_text = ""
    for record in records:
        if "SpaceAfter=No" in record["misc"]:
            lemmatized_text += record["lemma"]
        else:
            lemmatized_text += record["lemma"] + " "
    return lemmatized_text.strip()
