from app.workflows.workflow_services import LLMAdapter
from typing import cast
from app.schemas.catalogues.authority import PersonRecord
from app.schemas.catalogues.authority import Role
from app.schemas.catalogues.disambiguate import (
    PersonDisambiguationOutput,
)
from app.schemas.domain.bibliography_extraction import BibliographyRecord
import logging
from .disambiguation_prompt import get_person_disambiguation_prompt

logger = logging.getLogger(__name__)


def disambiguate_LLM(
    llm_client: LLMAdapter,
    model: str,
    candidates_person_info: list[PersonRecord],
    extracted_bib_data: BibliographyRecord,
    roles: list[Role],
) -> PersonDisambiguationOutput:
    logger.info(
        f"Calling LLM for person disambiguation with {len(candidates_person_info)} candidates, "
        f"model: {model}"
    )

    messages = [
        {
            "role": "system",
            "content": "Jsi asistent pro rozlišení autorů knih na základě bibliografických údajů a informací z autoritních záznamů.",
        },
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
        },
    ]
    try:
        result = llm_client.chat_completion_structured_output(
            model, messages, response_format=PersonDisambiguationOutput, temperature=0.1
        )

        result_obj = cast(PersonDisambiguationOutput, result)

    except Exception as e:
        logger.error(f"LLM disambiguation call failed: {e}", exc_info=True)
        raise
    return result_obj
