import io
import json
import uuid
from PIL import Image
import base64
import re
import Levenshtein


def try_and_parse_response(response):
    if response.startswith("```json"):
        return json.loads(response.strip("```json"))
    elif response.startswith("{") and response.endswith("}"):
        return json.loads(response)
    else:
        if response.startswith("```"):
            return json.loads(response.strip("```"))
        else:
            raise ValueError("Response is not valid JSON")


def encode_image(image: Image.Image):
    img_byte_arr = io.BytesIO()
    image.save(img_byte_arr, format="JPEG")
    image_bytes = img_byte_arr.getvalue()

    base64_img = base64.b64encode(image_bytes).decode("utf-8")
    return base64_img


def _default_normalizer(s: str) -> str:
    s = s.strip()
    s = re.sub(r"\s+", " ", s)
    return s


def compare_levenshtein(extracted_name: str, authority_name: str):
    return Levenshtein.ratio(extracted_name, authority_name)


def create_uuid() -> str:
    return str(uuid.uuid4())
