import logging
from typing import cast
from openai.types.chat import (
    ChatCompletionMessageParam,
    ChatCompletionContentPartParam,
)
from app.schemas.protocols import LLMClient
from app.schemas.domain.bibliography_extraction import BibliographyRecord
from app.schemas.workflow.title_normalization import TitleNormalizationLLM
from app.utils import try_and_parse_response

logger = logging.getLogger(__name__)


def normalize_publisher_name_llm(name: str, llm_client: LLMClient, model: str) -> str:
    messages: list[ChatCompletionMessageParam] = [
        {
            "role": "system",
            "content": "Jsi pomocník pro normalizaci názvů nakladatelství. Tvým úkolem je převést zadaný název do 1. pádu (nominativu). Odpovídej pouze normalizovaným názvem, nic jiného.",
        },
        {
            "role": "user",
            "content": f"Převeď název nakladatele '{name}' do 1. pádu (nominativu). Pokud je již v 1. pádu, vrať jej beze změny. Pokud se jedná o jméno osoby, také jej převeď do 1. pádu.",
        },
    ]
    try:
        normalized_name = llm_client.chat_completion(
            model=model,
            messages=messages,
            temperature=0.1,
        )
        return normalized_name.strip()
    except Exception as e:
        logger.error(f"LLM normalization failed for {name}: {e}")
        return name


def normalize_publishing_place_llm(
    place: str, llm_client: LLMClient, model: str
) -> str:
    messages: list[ChatCompletionMessageParam] = [
        {
            "role": "system",
            "content": "Jsi pomocník pro normalizaci názvů míst vydání. Tvým úkolem je převést zadaný název do správné podoby (odstranění předložek, správná kapitalizace). Odpovídej pouze normalizovaným názvem, nic jiného.",
        },
        {
            "role": "user",
            "content": f"Převeď název místa vydání '{place}' do správné podoby (odstranění předložek, správná kapitalizace). Pokud je již ve správné podobě, vrať jej beze změny.",
        },
        {
            "role": "user",
            "content": "Příklady:\n'V Praze' -> 'Praha'\n'Město Brno' -> 'Brno'\n'v Novém Jičíně' -> 'Nový Jičín' \n'In Brünn' -> 'Brünn'",
        },
    ]
    try:
        normalized_place = llm_client.chat_completion(
            model=model,
            messages=messages,
            temperature=0.1,
        )
        return normalized_place.strip()
    except Exception as e:
        logger.error(f"LLM normalization failed for {place}: {e}")
        return place


def normalize_title_llm(
    title: str,
    subtitle: str | None,
    llm_client: LLMClient,
    model: str,
    language_hint: str,
) -> TitleNormalizationLLM:
    payload = {
        "title": title,
        "subtitle": subtitle or "",
        "language_hint": language_hint,
    }
    messages: list[ChatCompletionMessageParam] = [
        {
            "role": "system",
            "content": (
                "You normalize book titles. Return ONLY JSON with keys "
                '"normalized_title" and "normalized_subtitle".'
            ),
        },
        {
            "role": "user",
            "content": (
                "Rules:\n"
                "- Preserve word order, punctuation, and diacritics.\n"
                "- Do NOT remove or add words.\n"
                "- ONLY fix capitalization (sentence case for the language).\n"
                "- Keep acronyms ALL CAPS if they appear all-caps in input.\n"
                "- Do NOT drop leading conjunctions/prepositions.\n\n"
                f"Input JSON: {payload}"
            ),
        },
    ]
    try:
        result_obj = llm_client.chat_completion_structured_output(
            model=model,
            messages=messages,
            response_format=TitleNormalizationLLM,
            temperature=0.1,
        )
        return cast(TitleNormalizationLLM, result_obj)
    except Exception as e:
        logger.warning(
            "Structured LLM normalization failed, falling back to original values: %s",
            e,
        )
        return TitleNormalizationLLM(
            normalized_title=title,
            normalized_subtitle=subtitle or "",
        )


def normalize_series_name_llm(name: str, llm_client: LLMClient, model: str) -> str:
    messages: list[ChatCompletionMessageParam] = [
        {
            "role": "system",
            "content": "Jsi pomocník pro normalizaci názvů edic. Tvým úkolem je převést zadaný název do 1. pádu (nominativu). Odpovídej pouze normalizovaným názvem, nic jiného.",
        },
        {
            "role": "user",
            "content": f"Převeď název edice '{name}' do 1. pádu (nominativu). Pokud je již v 1. pádu, vrať jej beze změny.",
        },
    ]
    try:
        normalized_name = llm_client.chat_completion(
            model=model,
            messages=messages,
            temperature=0.1,
        )
        return normalized_name.strip()
    except Exception as e:
        logger.error(f"LLM normalization failed for {name}: {e}")
        return name


def prepare_extraction_content(
    prompt: str, base64_images: list[str]
) -> list[ChatCompletionContentPartParam]:
    """
    Prepares the content array for LLM API call.

    Args:
        prompt: The text prompt for extraction
        base64_images: List of base64-encoded images

    Returns:
        List of content items for the LLM API
    """
    content: list[ChatCompletionContentPartParam] = [{"type": "text", "text": prompt}]

    for base64_img in base64_images:
        content.append(
            {
                "type": "image_url",
                "image_url": {"url": f"data:image/jpeg;base64,{base64_img}"},
            }
        )

    return content


def parse_bibliography_response(raw_response: str) -> BibliographyRecord:
    """
    Parses the raw LLM response into a BibliographyRecord.

    Args:
        raw_response: Raw text response from LLM

    Returns:
        BibliographyRecord: Parsed bibliography data

    Raises:
        ValueError: If parsing fails
    """
    try:
        response_dict = try_and_parse_response(raw_response)
        logger.info("Successfully parsed LLM response for bibliography extraction")
    except ValueError as e:
        logger.error(f"Failed to parse LLM response: {e}")
        raise ValueError(f"Failed to parse LLM response: {e}")

    return BibliographyRecord(**response_dict)


def extract_bib_info(
    llm_client: LLMClient,
    model: str,
    prompt: str,
    base64_images: list[str],
) -> BibliographyRecord:
    """
    Extracts bibliography information from images using a vLLM.

    Args:
        llm_client: The LLM client
        model: The model name to use
        prompt: The extraction prompt text
        base64_images: List of base64-encoded images

    Returns:
        BibliographyRecord: The extracted bibliography record

    Raises:
        ValueError: If response parsing fails
        Exception: If LLM API call fails
    """
    logger.info(f"Starting bibliography extraction with {len(base64_images)} images")

    content = prepare_extraction_content(prompt, base64_images)

    messages: list[ChatCompletionMessageParam] = [{"role": "user", "content": content}]
    raw_response = llm_client.chat_completion(
        model=model,
        messages=messages,
        temperature=0.1,
    )

    bibliography_record = parse_bibliography_response(raw_response)

    return bibliography_record


def clean_record(llm_client: LLMClient, model: str, prompt: str) -> BibliographyRecord:
    logger.info("Starting bibliography record cleaning")

    logger.info("Calling LLM API for record cleaning with model: gemini-2.5-flash")
    messages: list[ChatCompletionMessageParam] = [
        {"role": "user", "content": [{"type": "text", "text": prompt}]}
    ]

    try:
        response = llm_client.chat_completion(model, messages, temperature=0.1)
        logger.info("Cleaning LLM call successful")
    except Exception as e:
        logger.error(f"LLM API call for cleaning failed: {e}", exc_info=True)
        raise

    extracted_bibliography_data = parse_bibliography_response(response)

    logger.info("Record cleaning completed successfully")
    logger.debug(
        f"Record after cleaning: {extracted_bibliography_data.model_dump_json(indent=2)}"
    )

    return extracted_bibliography_data
