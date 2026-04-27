import logging
from typing import Optional

from app.schemas.MARC.fields import MARCDataField, MARCFieldCandidate, MARCFieldValue, MARCSubfield
from app.schemas.workflow.provenance import Step, StepKind, Stage
from app.workflows.books.tasks.assign_bib_info.helpers.llm_helpers import normalize_publisher_name_llm
from app.workflows.helpers.udpipe import normalize_name_udpipe

logger = logging.getLogger(__name__)


def f264_publisher_steps(
    places_of_publishing: Optional[list[str]],
    publishers: Optional[list[str]],
    normalized_publishers: Optional[list[str]],
    year_of_publishing: Optional[int],
) -> list[Step]:
    """
    A helper function to create provenance steps for assigning the MARC 264 field based on the extracted publishing information.

    Args:
        places_of_publishing: List of places of publishing
        publishers: List of publisher names
        normalized_publishers: List of normalized publisher names
        year_of_publishing: Year of publishing

    Returns:
        List of Step objects representing the provenance of the 264 field assignment
    """
    steps = []
    step_extraction_description = ""
    step_assignment_description = "Přiřazení MARC pole 264 pro"
    if places_of_publishing:
        step_extraction_description += (
            f"Místa vydání '{', '.join(places_of_publishing)}'"
        )
        step_assignment_description += (
            f" místo vydání '{', '.join(places_of_publishing)}'"
        )
    if publishers:
        step_extraction_description += f", vydavatelé '{', '.join(publishers)}'"
    if year_of_publishing:
        step_extraction_description += f" a rok vydání '{year_of_publishing}'"
        step_assignment_description += f" rok vydání '{year_of_publishing}'"

    step_extraction = Step(
        kind=StepKind.EXTRACTION,
        description=step_extraction_description.lstrip(", ")
        + " extrahovány z fotografií pomocí vLLM.",
    )

    steps.append(step_extraction)
    if (
        publishers
        and normalized_publishers
        and len(normalized_publishers) == len(publishers)
    ):
        normalization_descriptions = ""
        for original, normalized in zip(publishers, normalized_publishers):
            if original != normalized:
                normalization_descriptions += (
                    f"Normalizace názvu vydavatele '{original}' na '{normalized}'. "
                )
            step_assignment_description += f", vydavatel '{normalized}'"

        if normalization_descriptions:
            step_normalization = Step(
                kind=StepKind.NORMALIZATION,
                description=normalization_descriptions,
            )
            steps.append(step_normalization)

    step_extraction = Step(
        kind=StepKind.ASSIGNMENT,
        description=step_assignment_description + ".",
    )
    steps.append(step_extraction)
    return steps


def assign_f264_publisher(
    places_of_publishing: Optional[list[str]],
    publishers: Optional[list[str]],
    year_of_publishing: Optional[int],
    udpipe_service_url: str,
    llm_client=None,
    text_model: Optional[str] = None,
) -> Optional[MARCDataField]:
    """
    Creates the MARC 264 field for publisher information. Based on the extracted places of publishing, publishers, and year of publishing data.
    Args:
        places_of_publishing: List of places of publishing
        publishers: List of publisher names
        year_of_publishing: Year of publishing
        processed_image_names: List of processed image filenames for the book
    Returns:
        Optional[MARCDataField]: The assigned MARC field or None if no relevant data is provided
    """
    if not places_of_publishing and not publishers and not year_of_publishing:
        return None

    # $a - Place of publication
    subfields = []
    if places_of_publishing:
        for i, place in enumerate(places_of_publishing):
            place_value = place.strip()
            if i < len(places_of_publishing) - 1:
                place_value += " ;"
            else:
                place_value += " :"
            subfields.append(MARCSubfield(code="a", value=place_value))

    # $b - Publisher name
    normalized_publishers = []
    if publishers:
        for publisher in publishers:
            publisher = publisher.strip()
            if llm_client and text_model:
                publisher_normalized = normalize_publisher_name_llm(
                    publisher, llm_client, text_model
                )
            else:
                publisher_normalized = normalize_name_udpipe(
                    publisher, udpipe_service_url
                )

            normalized_publishers.append(publisher_normalized)
            if publisher != publisher_normalized:
                logger.info(
                    f"Normalized publisher name from '{publisher}' to '{publisher_normalized}'"
                )
            publisher_normalized += ","
            subfields.append(MARCSubfield(code="b", value=publisher_normalized))

    steps = f264_publisher_steps(
        places_of_publishing, publishers, normalized_publishers, year_of_publishing
    )
    # $c - Date of publication
    if year_of_publishing:
        year = str(year_of_publishing)
        subfields.append(MARCSubfield(code="c", value=year))

    candidate = MARCFieldCandidate(
        provenance=steps,
        is_extracted=True,
        score=0.75,
        MARC_representation=MARCFieldValue(
            ind1=None,
            ind2="1",
            subfields=subfields,
        ),
    )

    field = MARCDataField(
        MARC_code="264",
        repeatable=True,
        stage=Stage.DRAFT,
        candidates=[candidate],
    )

    return field
