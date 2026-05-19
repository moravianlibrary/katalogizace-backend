from app.MARC.notes_f500_520.notes import assign_f500_note
from app.domain.enums import ImageCategory
from app.MARC.index_f500_008.index import has_index, assign_f500_index
import logging

from app.MARC.content_media_carrier_f336_337_338.types import assign_f336_content_type, assign_f337_media_type, assign_f338_carrier_type
from app.MARC.control_fields.control import assign_f003_control_number_identifier, assign_f005_current_date_time, assign_f008_control_field
from app.MARC.country_code_f044.country_code import assign_country_codes
from app.MARC.country_code_f044.field import assign_f044_country_code
from app.MARC.cataloging_source_f040.source import assign_f040_cataloging_source
from app.MARC.edition_f250.edition import assign_f250_edition
from app.MARC.language_f041_546.language import assign_546_language_note_retro, assign_f041_language
from app.MARC.people_f100_700.people import process_people
from app.MARC.physical_description_f300.physical import assign_f300_physical_description
from app.MARC.publication_f264.publication import assign_f264_publisher
from app.MARC.series_f490_830.series import assign_series
from app.MARC.standard_identifiers_f020.isbn import assign_f020_isbn
from app.MARC.title_f245.title import assign_title_fields
from app.core.settings import LibrarySettings
from app.schemas.MARC.fields import MARCControlField
from app.schemas.catalogues.authority import ResponsiblePerson, Role
from app.schemas.workflow.context import WorkflowContext
from app.schemas.workflow.provenance import Stage, Step, StepKind
from app.services.book_service import BookService
from app.workflows.books.tasks.assign_bib_info.helpers.llm_helpers import normalize_title_llm
from app.workflows.workflow_services import LLMAdapter
logger = logging.getLogger(__name__)


def is_role_present(responsible_persons: list[ResponsiblePerson], role: Role) -> bool:
    for person in responsible_persons:
        if role in person.roles:
            return True
    return False


def normalize_title(
    workflow_ctx: WorkflowContext,
    llm_client: LLMAdapter,
    text_model: str,
) -> list[Step]:
    steps = []
    raw = workflow_ctx.raw_extracted_bibliography
    if not raw.title:
        return steps
    result = normalize_title_llm(
        raw.title.strip(),
        raw.subtitle.strip() if raw.subtitle else None,
        raw.original_title.strip() if raw.original_title else None,
        raw.original_subtitle.strip() if raw.original_subtitle else None,
        llm_client,
        text_model,
        raw.language if raw.language else "cs",
    )
    if result.title != raw.title:
        steps.append(
            Step(
                kind=StepKind.NORMALIZATION,
                description=f"Normalizace názvu '{raw.title}' na '{result.title}'.",
            )
        )
    if raw.subtitle:
        if result.subtitle != raw.subtitle:
            steps.append(
                Step(
                    kind=StepKind.NORMALIZATION,
                    description=f"Normalizace podnázvu '{raw.subtitle}' na '{result.subtitle}'.",
                )
            )
    workflow_ctx.normalized_title_info = result
    return steps


async def assign_fields(
    workflow_ctx: WorkflowContext,
    SKC_connection,
    library_config: LibrarySettings,
    text_model: str,
    llm_client: LLMAdapter,
    book_service: BookService,
    udpipe_service_url: str = "http://localhost:8001",
):
    """
    Assigns candidates to various MARC fields in the workflow context based on extracted bibliography data.
    Args:
        workflow_ctx: The workflow context object
        processed_image_names: List of processed image filenames for the book
    Returns:
        None (modifies workflow_ctx in place)
    """
    logger.info("Starting MARC field assignment")

    process_people(workflow_ctx)

    extracted_bibliography_data = workflow_ctx.raw_extracted_bibliography
    steps_title_normalization = normalize_title(workflow_ctx, llm_client, text_model)

    country_codes_assignment = assign_country_codes(
        extracted_bibliography_data.publishing_places(), llm_client, text_model
    )

    f003 = assign_f003_control_number_identifier(library_config.MARC_organization_code)
    if f003 is not None:
        workflow_ctx.control_fields.setdefault("003", []).append(f003)

    f005 = assign_f005_current_date_time()
    if f005 is not None:
        workflow_ctx.control_fields.setdefault("005", []).append(f005)
    f008 = await assign_f008_control_field(
        extracted_bibliography_data,
        country_codes_assignment,
    )


    f020 = assign_f020_isbn(SKC_connection, extracted_bibliography_data.isbn)
    if f020 is not None:
        workflow_ctx.data_fields.setdefault("020", []).append(f020)

    f040 = assign_f040_cataloging_source(library_config.sigla)
    if f040 is not None:
        workflow_ctx.data_fields.setdefault("040", []).append(f040)

    has_translation = extracted_bibliography_data.translated_from is not None or len(extracted_bibliography_data.translators) > 0
    f041 = assign_f041_language(
        extracted_bibliography_data.language,
        extracted_bibliography_data.translated_from,
        has_translation,
    )
    if f041 is not None:
        workflow_ctx.data_fields.setdefault("041", []).append(f041)

    if has_translation and extracted_bibliography_data.translated_from is None:
        f500_translated = assign_f500_note("překlad")
        workflow_ctx.data_fields.setdefault("500", []).append(f500_translated)

    if country_codes_assignment and len(country_codes_assignment.places_assignment) > 1:
        f044 = await assign_f044_country_code(
            country_codes_assignment.places_assignment, 
        )

        if f044 is not None:
            workflow_ctx.data_fields.setdefault("044", []).append(f044)

    title_fields = assign_title_fields(
        extracted_bibliography_data.title,
        extracted_bibliography_data.subtitle,
        extracted_bibliography_data.responsibility_statement,
        workflow_ctx.normalized_title_info,
        workflow_ctx.responsible_persons,
        steps_title_normalization,
    )
    for field in title_fields:
        workflow_ctx.data_fields.setdefault(field.MARC_code, []).append(field)

    f250 = assign_f250_edition(
        extracted_bibliography_data.edition,
        extracted_bibliography_data.edition_responsibility,
    )
    if f250 is not None:
        workflow_ctx.data_fields.setdefault("250", []).append(f250)

    f264_fields = assign_f264_publisher(
        extracted_bibliography_data.publishing_info,
    )
    if f264_fields:
        workflow_ctx.data_fields.setdefault("264", []).extend(f264_fields)

    illustrated = is_role_present(workflow_ctx.responsible_persons, Role.ILLUSTRATOR)
    page_categories = [
        category
        for image in workflow_ctx.images
        for category in image.page_categories
    ]
    if workflow_ctx.physical_description is not None:
        f300 = await assign_f300_physical_description(
            workflow_ctx.physical_description,
            page_categories,
            illustrated,
            book_service,
            workflow_ctx.book_id,
        )
        if f300 is not None:
            workflow_ctx.data_fields.setdefault("300", []).append(f300)
    else:
        await book_service.add_book_warning(
            workflow_ctx.book_id,
            "Fyzický popis (pole 300): počet stran a velikost nebylo možné určit.",
        )

    f336 = assign_f336_content_type()
    workflow_ctx.data_fields.setdefault("336", []).append(f336)

    f337 = assign_f337_media_type()
    workflow_ctx.data_fields.setdefault("337", []).append(f337)

    f338 = assign_f338_carrier_type()
    workflow_ctx.data_fields.setdefault("338", []).append(f338)

    f490, f830 = assign_series(
        extracted_bibliography_data.series,
        extracted_bibliography_data.volume,
        llm_client,
        text_model,
    )
    if f490 is not None:
        workflow_ctx.data_fields.setdefault("490", []).append(f490)
    if f830 is not None:
        workflow_ctx.data_fields.setdefault("830", []).append(f830)

    image_categories: list[ImageCategory] = [category for image in workflow_ctx.images for category in image.page_categories]
    if has_index(image_categories):
        f500 = assign_f500_index()
        workflow_ctx.data_fields.setdefault("500", []).append(f500)
        f008.index = "1"

    f546 = assign_546_language_note_retro(extracted_bibliography_data.printing_style)
    if f546 is not None:
        workflow_ctx.data_fields.setdefault("546", []).append(f546)

    if f008 is not None:
        f008_rendered = f008.build_008_string()
        f008_field = MARCControlField(
            MARC_code="008",
            stage=Stage.DRAFT,
            value=f008_rendered,
        )
        workflow_ctx.control_fields.setdefault("008", []).append(f008_field)

    assigned_fields = [k for k, v in workflow_ctx.data_fields.items() if v]
    logger.info(
        f"MARC field assignment complete. Assigned fields: {', '.join(assigned_fields)}"
    )
