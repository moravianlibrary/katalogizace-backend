from shared.models.catalogues.authority import PersonRecord
from shared.models.catalogues.authority import Role
from shared.models.catalogues.disambiguate import (
    PersonDisambiguationOutput,
)
from shared.models.domain.bibliography_extraction import BibliographyRecord
import logging
from shared.utils import try_and_parse_response
from .disambiguation_prompt import get_person_disambiguation_prompt
from shared.models.protocols import LLMClient

logger = logging.getLogger(__name__)


def disambiguate_LLM(
    llm_client: LLMClient,
    model: str,
    candidates_person_info: list[PersonRecord],
    extracted_bib_data: BibliographyRecord,
    roles: list[Role],
    temperature: float = 0.4,
) -> PersonDisambiguationOutput:
    logger.info(
        f"Calling LLM for person disambiguation with {len(candidates_person_info)} candidates, "
        f"model: {model}"
    )

    try:
        result = llm_client.chat_completion(
            model=model,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": get_person_disambiguation_prompt(
                                extracted_bib_data, candidates_person_info, roles
                            ),
                        }
                    ],
                }
            ],
            temperature=temperature,
        )

    except Exception as e:
        logger.error(f"LLM disambiguation call failed: {e}", exc_info=True)
        raise

    try:
        result_dict = try_and_parse_response(result)
        person_assessments = PersonDisambiguationOutput.model_validate(result_dict)
        logger.info(
            f"Successfully parsed {len(person_assessments.record_assessments)} disambiguation assessments"
        )
        logger.debug(f"Assessments: {person_assessments}")
        return person_assessments
    except Exception as e:
        logger.error(f"Failed to parse LLM disambiguation response: {e}", exc_info=True)
        logger.debug(f"Raw LLM response: {result}")
        raise
