from app.core.settings import get_workflow_settings
from openai import OpenAI
import logging
from typing import cast
from app.workflows.workflow_services import LLMAdapter
from openai.types.chat import (
    ChatCompletionMessageParam,
    ChatCompletionContentPartParam,
)
from app.schemas.protocols import LLMClient
from app.schemas.domain.bibliography_extraction import BibliographyRecord
from app.schemas.workflow.title_normalization import (
    TitleNormalization, PublisherNormalization, SeriesNormalization, PlaceNormalization, NamesNormalization
)
from app.utils import try_and_parse_response

logger = logging.getLogger(__name__)


def normalize_publisher_name_llm(name: str, llm_client: LLMAdapter, model: str) -> str:
    """
    Normalizes publisher names using an LLM. It sends a prompt to the LLM to convert the publisher name to nominative case. If the LLM fails, it returns the original name.

    Args:
        name: The original publisher name to normalize
        llm_client: The LLM client to use for API calls
        model: The name of the LLM model to use
    Returns:
        The normalized publisher name, or the original name if normalization fails
    """
    messages: list[ChatCompletionMessageParam] = [
        {
            "role": "system",
            "content": (
                "Jsi pomocník pro normalizaci názvů nakladatelství. "
                "Vrať pouze strukturovaný výstup."
            ),
        },
        {
            "role": "user",
            "content": (
                f"""Převeď název nakladatele '{name}' do 1. pádu (nominativu). 
                Pokud je již v 1. pádu, vrať jej beze změny. 
                Pokud název obsahuje zkratky obchodní společnosti, které nejsou důležité pro identifikaci nakladatelství, tak je odstraň
                Pokud se jedná o jméno osoby, také jej převeď do 1. pádu.

                Příklady:
                vydáno universitní kanceláří -> universitní kancelář
                verlag von Gustav Frisher -> Gustav Frisher
                """
            ),
        },
    ]
    try:
        result_obj = llm_client.chat_completion_structured_output(
            model=model,
            messages=messages,
            response_format=PublisherNormalization,
            temperature=0.1,
        )
        result_obj = cast(PublisherNormalization, result_obj)
        return result_obj.normalized_publisher.strip()
    except Exception as e:
        logger.error(f"LLM normalization failed for {name}: {e}")
        return name

def lemmatize_name_llm(name_str: str, llm_client: LLMAdapter, model: str) -> NamesNormalization:
    messages: list[ChatCompletionMessageParam] = [
        {
            "role": "system",
            "content": (
                "Jsi pomocník pro lemmatizaci jmen. "
                "Vrať pouze strukturovaný výstup."
            ),
        },
        {
            "role": "user",
            "content": f"""
            Převeď následující string jmen obsahující osoby zodpovědné za vznik knihy do seznamu jmen v lemmatizované formě (základní tvar).
            Odstraň spojky a předložky, které nejsou nutnou součástí jména.


            Příklady:

            'ilustroval Josef Lada a Karel Čapek' -> ['Josef Lada', 'Karel Čapek']
            'von Karl Brückner' -> ['Karl Brückner']
            'written by Alfred Hamming' -> ['Alfred Hamming']
            'napsáno Karolínou Světlou' -> ['Karolína Světlá']
            'Jan Roháč z Dubé' -> ['Jan Roháč z Dubé']
            'Josef Maršálek' -> ['Josef Maršálek']

            
            VSTUP:
            {name_str}
            """
        },
    ]
    try:
        result_obj = llm_client.chat_completion_structured_output(
            model=model,
            messages=messages,
            response_format=NamesNormalization,
            temperature=0.1,
        )
        result_obj = cast(NamesNormalization, result_obj)
        return result_obj
    except Exception as e:
        logger.error(f"LLM normalization failed for {name_str}: {e}")
        return NamesNormalization(lemmatized_names=[name_str])
#
def normalize_publishing_place_llm(
    place: str, llm_client: LLMAdapter, model: str
) -> str:
    """
    Normalizes publishing place names using an LLM. It sends a prompt to the LLM to convert the place name to a normalized form (removing prepositions, fixing capitalization).
    If the LLM fails, it returns the original place name.

    Args:
        place: The original place name to normalize
        llm_client: The LLM client to use for API calls
        model: The name of the LLM model to use
    Returns:
        The normalized place name, or the original place name if normalization fails
    """
    messages: list[ChatCompletionMessageParam] = [
        {
            "role": "system",
            "content": (
                "Jsi pomocník pro normalizaci názvů míst vydání. "
                "Vrať pouze strukturovaný výstup."
            ),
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
        result_obj = llm_client.chat_completion_structured_output(
            model=model,
            messages=messages,
            response_format=PlaceNormalization,
            temperature=0.1,
        )
        result_obj = cast(PlaceNormalization, result_obj)
        return result_obj.normalized_place.strip()
    except Exception as e:
        logger.error(f"LLM normalization failed for {place}: {e}")
        return place



def normalize_title_llm(
    title: str,
    subtitle: str | None,
    original_title: str | None,
    original_subtitle: str | None,
    llm_client: LLMAdapter,
    model: str,
    language_hint: str,
) -> TitleNormalization:
    """
    Normalizes book titles using an LLM. It sends a prompt to the LLM to convert the title to a normalized form (fixing capitalization, preserving word order, etc.).
    If the LLM fails, it returns the original title.

    Args:
        title: The original title to normalize
        subtitle: The original subtitle to normalize (optional)
        llm_client: The LLM client to use for API calls
        model: The name of the LLM model to use
        language_hint: A hint about the language of the input

    Returns:
        A TitleNomalization object containing the normalized title and subtitle
    """
    payload = {
        "title": title.replace(".", "").strip(),
        "subtitle": subtitle,
        "original_language_title": original_title.replace(".", "").strip() if original_title else None,
        "original_language_subtitle": original_subtitle,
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

                f"""

                You normalize book titles and subtitles.

                Return ONLY JSON with keys:
                - "title"
                - "subtitle"
                - "original_title" - the title in the original language (applicable when the book was translated)
                - "original_subtitle" - the subtitle in the original language (applicable when the book was translated)

                Capitalization rules (strict):
                1) Fix irregular mixed casing in every word.
                2) If a word is ALL CAPS and has more than 1 letter, convert it to normal title casing unless it is a known acronym.
                3) Preserve acronyms as ALL CAPS only when they are obvious acronyms (e.g., USA, UNESCO, ČR, ISBN).
                4) For non-acronym words, use normal orthography for the detected language (or closest likely language).
                5) Do not transliterate, translate, add, remove, or reorder words.
                6) Preserve punctuation and diacritics.
                7) If the subtitle is a direct continuation of the title, make sure the casing is consistent and gramaticaly correct. E.g. do not capitalize the first word of the subtitle if it is a continuation of the title.
                8) If the subtitle begins with a conjunction or preposition or article, make it lowercase unless it is gramatically correct to capitalize it (e.g. if the subtitle is a standalone sentence or starts with a proper noun, it should be capitalized).

                Examples:
                input: {{title: 'STIChOTVORENIJa', subtitle: None, original_title: None, original_subtitle: None, language_hint: 'rus'}}
                output: {{title: 'Stichotvorenija', subtitle: None, original_title: None, original_subtitle: None}}

                input: {{title: 'Die Verwandlung', subtitle: 'Ein Roman in 3 Teilen', original_title: None, original_subtitle: None, language_hint: 'deu'}}
                output: {{title: 'Die Verwandlung', subtitle: 'ein Roman in 3 Teilen', original_title: None, original_subtitle: None}}

                payload:
                {payload}
                """

            ),
        },
    ]
    try:
        result_obj = llm_client.chat_completion_structured_output(
            model=model,
            messages=messages,
            response_format=TitleNormalization,
            temperature=0.1,
        )
        return cast(TitleNormalization, result_obj)
    except Exception as e:
        logger.warning(
            "Structured LLM normalization failed, falling back to original values: %s",
            e,
        )
        return TitleNormalization(
            title=title,
            subtitle=subtitle,
            original_title=original_title,
            original_subtitle=original_subtitle
        )


def normalize_series_name_llm(name: str, llm_client: LLMAdapter, model: str) -> str:
    """
    Normalizes series names using an LLM. It sends a prompt to the LLM to convert the series name to a normalized form (fixing capitalization, preserving word order, etc.).
    If the LLM fails, it returns the original series name.

    Args:
        name: The original series name to normalize
        llm_client: The LLM client to use for API calls
        model: The name of the LLM model to use

    Returns:
        The normalized series name, or the original series name if normalization fails
    """
    messages: list[ChatCompletionMessageParam] = [
        {
            "role": "system",
            "content": (
                "Jsi pomocník pro normalizaci názvů edic. "
                "Vrať pouze strukturovaný výstup."
            ),
        },
        {
            "role": "user",
            "content": f"Převeď název edice '{name}' do 1. pádu (nominativu). Pokud je již v 1. pádu, vrať jej beze změny.",
        },
    ]
    try:
        result_obj = llm_client.chat_completion_structured_output(
            model=model,
            messages=messages,
            response_format=SeriesNormalization,
            temperature=0.1,
        )
        result_obj = cast(SeriesNormalization, result_obj)
        return result_obj.normalized_series.strip()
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


def extract_bib_info(
    llm_client: LLMAdapter,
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
        Exception: If LLM API call fails or structured parsing fails
    """
    logger.info(f"Starting bibliography extraction with {len(base64_images)} images")

    content = prepare_extraction_content(prompt, base64_images)

    messages: list[ChatCompletionMessageParam] = [{"role": "user", "content": content}]
    result_obj = llm_client.chat_completion_structured_output(
        model=model,
        messages=messages,
        response_format=BibliographyRecord,
        temperature=0.1,
    )
    return cast(BibliographyRecord, result_obj)


def clean_record(llm_client: LLMClient, model: str, prompt: str) -> BibliographyRecord:
    logger.info("Starting bibliography record cleaning")

    messages: list[ChatCompletionMessageParam] = [
        {"role": "user", "content": [{"type": "text", "text": prompt}]}
    ]

    try:
        response = llm_client.chat_completion(model, messages, temperature=0.1)
        logger.info("Cleaning LLM call successful")
    except Exception as e:
        logger.error(f"LLM API call for cleaning failed: {e}", exc_info=True)
        raise

    response_dict = try_and_parse_response(response)
    extracted_bibliography_data = BibliographyRecord(**response_dict)

    logger.info("Record cleaning completed successfully")
    logger.debug(
        f"Record after cleaning: {extracted_bibliography_data.model_dump_json(indent=2)}"
    )

    return extracted_bibliography_data


if __name__ == "__main__":
# {'title': 'STIChOTVORENIJa', 'subtitle': None, 'original_title': None, 'original_subtitle': None, 'language_hint': 'rus'}
    from rich import print
    workflow_settings = get_workflow_settings()
    llm_api = LLMAdapter(
        OpenAI(
            base_url=workflow_settings.api_base_url,
            api_key=workflow_settings.api_key,
        )
    )
    res = normalize_title_llm(
        llm_client=llm_api,
        model=workflow_settings.api_model,
        title="Landwirthschaftliche Vermessungskunde.",
        subtitle="Ein Handbuch für Landwirthschafts- und Bauschulen, sowie zum Selbstunterricht für Landwirthe, Bautechniker und Forstleute",
        original_subtitle=None,
        original_title=None,
        language_hint=""
    )
    print(res)
