import logging
import re

from app.schemas.MARC.fields import (
    FeatureValue,
    MARCDataField,
    MARCFieldCandidate,
    MARCFieldValue,
    MARCSubfield,
)
from app.catalogue.query_anakon import AnakonRequestError, anakon_search_matching_fields
from app.schemas.catalogues.anakon import MatchingFieldItem
from app.schemas.domain.bibliography_extraction import PublishingGroup, PublishingInfo
from app.schemas.workflow.provenance import Step, StepKind, Stage

logger = logging.getLogger(__name__)

PUBLISHER_NAME_HINTS = (
    "verlag",
    "nakladatel",
    "vydavatel",
    "stamparija",
    "stamparije",
    "stamparija",
    "stamparije",
    "nakladatelstvi",
    "vydavatelství",
    "vydavatelstvi",
    "verlags",
    "verlag",
    "verlage",
)


def _first_four_digit_year(value: str | None) -> str | None:
    if not value:
        return None
    match = re.search(r"\d{4}", value)
    if not match:
        return None
    return match.group()


def _publication_date_from_copyright(copyright_date: str | None) -> str | None:
    copyright_year = _first_four_digit_year(copyright_date)
    if not copyright_year:
        return None
    return f"[{copyright_year}]"


def _copyright_date_for_marc(copyright_date: str | None) -> str | None:
    copyright_year = _first_four_digit_year(copyright_date)
    if not copyright_year:
        return None
    return f"©{copyright_year}"


def _has_publisher_name_hint(group: PublishingGroup) -> bool:
    return any(
        hint in publisher.casefold()
        for publisher in group.publisher_names
        for hint in PUBLISHER_NAME_HINTS
    )


def _is_effective_manufacturer(group: PublishingGroup) -> bool:
    return group.is_manufacturer and not _has_publisher_name_hint(group)


def _matching_field_key(item: MatchingFieldItem) -> tuple:
    field = item.field
    return (
        field.tag,
        field.ind1,
        field.ind2,
        tuple((subfield.code, subfield.value) for subfield in field.subfields),
    )


def _field_candidate_from_matching_264(
    item: MatchingFieldItem,
    steps: list[Step],
    total_count: int,
) -> MARCFieldCandidate:
    field = item.field
    score = item.count / total_count if total_count else 0
    return MARCFieldCandidate(
        provenance=[
            *steps,
            Step(
                kind=StepKind.AUTHORITY_SEARCH,
                description="Vyhledávání existujících polí 264 v Anakonu.",
            ),
        ],
        is_extracted=False,
        score=score,
        scoring_features={
            "anakon_occurrence_count": FeatureValue(value=item.count),
            "anakon_total_count": FeatureValue(value=total_count),
            "anakon_occurrence_ratio": FeatureValue(value=score),
        },
        MARC_representation=MARCFieldValue(
            ind1=field.ind1,
            ind2=field.ind2,
            subfields=field.subfields,
        ),
    )


def search_264_anakon(
    publishing_info: PublishingInfo,
    steps: list[Step],
    effective_year_of_publishing: str | None = None,
) -> list[MARCFieldCandidate]:
    matched_fields: dict[tuple, MatchingFieldItem] = {}
    year_query = effective_year_of_publishing or publishing_info.year_of_publishing

    def merge_results(results: list[MatchingFieldItem]) -> None:
        for item in results:
            key = _matching_field_key(item)
            if key in matched_fields:
                matched_fields[key].count += item.count
            else:
                matched_fields[key] = item.model_copy(deep=True)

    candidates = []
    for group in publishing_info.groups:
        places = [
            place.strip() for place in group.places_of_publishing if place.strip()
        ]
        publishers = [
            publisher.strip() for publisher in group.publisher_names if publisher.strip()
        ]
        if not places and not publishers:
            continue

        publisher_queries = publishers or [None]
        for publisher in publisher_queries:
            queries = [("a", place) for place in places]
            if publisher:
                queries.append(("b", publisher))
            if year_query:
                queries.append(("c", str(year_query).strip()))
            if not queries:
                continue

            try:
                results, _ = anakon_search_matching_fields(
                    field="264",
                    subfield_queries=queries,
                    bases=["MZK01", "MZK03"],
                    library="mzk",
                )
            except (AnakonRequestError, ValueError) as exc:
                logger.warning("Skipping Anakon 264 search: %s", exc)
                continue
            merge_results(results)

    total_count = sum(item.count for item in matched_fields.values())
    for item in sorted(
        matched_fields.values(), key=lambda result: result.count, reverse=True
    ):
        candidates.append(_field_candidate_from_matching_264(item, steps, total_count))
    return candidates


def f264_publisher_steps(
    publishing_info: PublishingInfo,
) -> list[Step]:
    """
    A helper function to create provenance steps for assigning the MARC 264 field based on the extracted publishing information.

    Args:
        publishing_info: Publication statement extracted from bibliography data

    Returns:
        List of Step objects representing the provenance of the 264 field assignment
    """
    steps = []
    places = [
        place
        for group in publishing_info.groups
        for place in group.places_of_publishing
    ]
    publishers = [
        publisher
        for group in publishing_info.groups
        for publisher in group.publisher_names
    ]

    extraction_parts = []
    step_assignment_description = "Přiřazení MARC pole 264 pro"
    if places:
        places_description = "', '".join(places)
        extraction_parts.append(f"místa vydání '{places_description}'")
        step_assignment_description += f" místa vydání '{places_description}'"
    if publishers:
        publishers_description = "', '".join(publishers)
        extraction_parts.append(f"vydavatelé '{publishers_description}'")
    if publishing_info.year_of_publishing:
        extraction_parts.append(f"rok vydání '{publishing_info.year_of_publishing}'")
        step_assignment_description += (
            f" rok vydání '{publishing_info.year_of_publishing}'"
        )
    if publishing_info.copyright_date:
        extraction_parts.append(f"datum copyrightu '{publishing_info.copyright_date}'")

    step_extraction = Step(
        kind=StepKind.EXTRACTION,
        description=", ".join(extraction_parts)
        + " extrahovány z fotografií pomocí vLLM.",
    )

    steps.append(step_extraction)
    for publisher in publishers:
        step_assignment_description += f", vydavatel '{publisher}'"

    step_extraction = Step(
        kind=StepKind.ASSIGNMENT,
        description=step_assignment_description + ".",
    )
    steps.append(step_extraction)
    return steps


def _append_places(subfields: list[MARCSubfield], group: PublishingGroup) -> None:
    places = [place.strip() for place in group.places_of_publishing if place.strip()]
    for index, place in enumerate(places):
        punctuation = " :" if index == len(places) - 1 else " ;"
        subfields.append(MARCSubfield(code="a", value=f"{place}{punctuation}"))


def _append_publishers(
    subfields: list[MARCSubfield],
    group: PublishingGroup,
    *,
    is_last_group: bool,
) -> None:
    publishers = [
        publisher.strip() for publisher in group.publisher_names if publisher.strip()
    ]
    for index, publisher in enumerate(publishers):
        if index < len(publishers) - 1:
            punctuation = " :"
        elif is_last_group:
            punctuation = ","
        else:
            punctuation = " ;"
        subfields.append(MARCSubfield(code="b", value=f"{publisher}{punctuation}"))


def is_only_manufacturer(publishing_info: list[PublishingInfo]) -> bool:
    if len(publishing_info) > 1:
        return False

    info = publishing_info[0]
    if len(info.groups) > 1:
        return False
    if not info.groups:
        return False
    only_manufacturer = [_is_effective_manufacturer(group) for group in info.groups]
    return all(only_manufacturer)


def add_unknown_publisher(publishing_info: list[PublishingInfo]):
    info = publishing_info[0]
    groups = info.groups
    places_of_publishing = [
        place for group in groups for place in group.places_of_publishing
    ]
    publisher_name = "[Nakladatel není známý]"
    year_of_publishing = info.year_of_publishing
    copyright_date = info.copyright_date

    info.year_of_publishing = None
    info.copyright_date = None
    publishing_info.append(
        PublishingInfo(
            year_of_publishing=year_of_publishing,
            copyright_date=copyright_date,
            groups=[
                PublishingGroup(
                    places_of_publishing=places_of_publishing,
                    publisher_names=[publisher_name],
                    is_manufacturer=False,
                )
            ],
        )
    )


def assign_f264_publisher(
    publishing_info: list[PublishingInfo],
) -> list[MARCDataField]:
    """
    Creates the MARC 264 field for publisher information. Based on the extracted places of publishing, publishers, and year of publishing data.
    Args:
        publishing_info: Publication statements with place, publisher, and year
        processed_image_names: List of processed image filenames for the book
    Returns:
        List of assigned MARC fields, empty if no relevant data is provided
    """
    fields = []
    if not publishing_info:
        return []
    only_manufacturer = is_only_manufacturer(publishing_info)
    if only_manufacturer:
        add_unknown_publisher(publishing_info)

    for info in publishing_info:
        effective_year_of_publishing = (
            info.year_of_publishing
            or _publication_date_from_copyright(info.copyright_date)
        )
        has_copyright_without_publication = not info.year_of_publishing and bool(
            effective_year_of_publishing
        )
        if not info.groups and not effective_year_of_publishing:
            continue

        is_manufacturer = False
        subfields = []
        groups_with_values = [
            group
            for group in info.groups
            if group.places_of_publishing or group.publisher_names
        ]
        for index, group in enumerate(groups_with_values):
            _append_places(subfields, group)
            _append_publishers(
                subfields,
                group,
                is_last_group=index == len(groups_with_values) - 1,
            )
            is_manufacturer = is_manufacturer or _is_effective_manufacturer(group)

        steps = f264_publisher_steps(info)
        if effective_year_of_publishing:
            subfields.append(MARCSubfield(code="c", value=effective_year_of_publishing))

        candidates = []
        candidates.append(
            MARCFieldCandidate(
                provenance=steps,
                is_extracted=True,
                score=0.75,
                MARC_representation=MARCFieldValue(
                    ind1=None,
                    ind2="3" if is_manufacturer else "1",
                    subfields=subfields,
                ),
            )
        )
        candidates.extend(
            search_264_anakon(
                publishing_info=info,
                steps=steps,
                effective_year_of_publishing=effective_year_of_publishing,
            )
        )

        fields.append(
            MARCDataField(
                MARC_code="264",
                repeatable=True,
                stage=Stage.DRAFT,
                candidates=candidates,
            )
        )
        copyright_date = _copyright_date_for_marc(info.copyright_date)
        if has_copyright_without_publication and copyright_date:
            fields.append(
                MARCDataField(
                    MARC_code="264",
                    repeatable=True,
                    stage=Stage.DRAFT,
                    candidates=[
                        MARCFieldCandidate(
                            provenance=steps,
                            is_extracted=True,
                            score=0.75,
                            MARC_representation=MARCFieldValue(
                                ind1=None,
                                ind2="4",
                                subfields=[
                                    MARCSubfield(code="c", value=copyright_date)
                                ],
                            ),
                        )
                    ],
                )
            )

    return fields


if __name__ == "__main__":
    from rich import print
    #
    publishing_info = [
        PublishingInfo(
            groups=[
                PublishingGroup(
                    places_of_publishing=["Beograd"],
                    publisher_names=["Državne"],
                    is_manufacturer=True,
                )
            ],
            year_of_publishing="1935",
        ),
        PublishingInfo(
            groups=[
                PublishingGroup(
                    places_of_publishing=["Beograd"],
                    publisher_names=["Publisher"],
                    is_manufacturer=False,
                )
            ],
            year_of_publishing="1935",
        ),
    ]
    fields = assign_f264_publisher(publishing_info)
    print(fields)


