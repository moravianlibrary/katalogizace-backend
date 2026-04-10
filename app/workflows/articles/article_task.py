from app.schemas.MARC.fields import (
    MARCControlField,
    MARCDataField,
    MARCSubfield,
    MARCFieldValue,
    MARCFieldCandidate,
)
from app.schemas.workflow.image import PageType
from pydantic import BaseModel, Field
import pymupdf
import logging
import io
import asyncio
from datetime import timedelta
from typing import cast
from hatchet_sdk import Context
from PIL import Image

from app.object_storage.S3Client import S3Client
from app.schemas.book import BookRecord
from app.services.book_service import BookService
from app.services.image_service import ImageService
from app.workflows.books.tasks.assign_bib_info.helpers.MARC_helpers import (
    assign_f336_content_type,
    assign_f337_media_type,
    assign_f338_carrier_type,
    assign_f500_note,
    assign_f300_illustrated,
    assign_f520_resume,
    assign_f655_genre,
)
from app.workflows.books.tasks.postprocessing.render import (
    render_MARC_json_candidates,
    select_best_candidates,
)
from app.workflows.books.tasks.preprocess_images.image_utils import create_thumbnail
from app.workflows.workflow_services import WorkflowServices, LLMAdapter
from app.core.settings import get_common_settings
from app.schemas.workflow.state import ProcessState
from app.schemas.MARC.records import ExistingMARCRecord
from openai.types.chat import (
    ChatCompletionMessageParam,
)
from app.workflows.books.tasks.query_catalogues.query_records_caslin import (
    search_for_existing_records,
)
from app.workflows.books.tasks.query_catalogues.query_AUT import search_for_person_AUT
from app.schemas.workflow.provenance import Step, StepKind, Stage

logger = logging.getLogger(__name__)
common_settings = get_common_settings()


async def search_with_timeout(search_func, timeout: int = 60):
    loop = asyncio.get_event_loop()
    try:
        return await asyncio.wait_for(
            loop.run_in_executor(None, search_func), timeout=timeout
        )
    except asyncio.TimeoutError:
        logger.warning(f"Search timed out after {timeout} seconds")
        return []


async def upload_thumbnail(
    article_id: int,
    image_id: int,
    image_bytes: bytes,
    book_service: BookService,
) -> None:
    image = await asyncio.to_thread(Image.open, io.BytesIO(image_bytes))
    image = await asyncio.to_thread(image.convert, "RGB")
    thumbnail = await asyncio.to_thread(create_thumbnail, image)

    thumb_io = io.BytesIO()
    await asyncio.to_thread(thumbnail.save, thumb_io, "JPEG")
    thumb_io.seek(0)
    thumb_len = len(thumb_io.getbuffer())

    await asyncio.to_thread(
        book_service.s3_storage_client.upload_image,
        article_id,
        str(image_id),
        "thumbnails",
        thumb_io,
        thumb_len,
    )


def build_minimal_marc_scaffold(title: str | None) -> dict[str, list[dict]]:
    mocked_title = title.strip() if title and title.strip() else "Mock article title"
    return {
        "245": [
            {
                "id": "245_1",
                "candidates": [
                    {
                        "id": "245_1_c1",
                        "score": 1.0,
                        "MARC_representation": {
                            "ind1": "0",
                            "ind2": "0",
                            "subfields": [{"code": "a", "value": mocked_title}],
                        },
                    }
                ],
                "selected_candidate_id": "245_1_c1",
            }
        ]
    }


def load_pdf(article_id: int, s3_client: S3Client) -> pymupdf.Document | None:
    pdf_bytes = s3_client.download_file(f"{article_id}/article.pdf")
    if pdf_bytes is None:
        return None
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    return doc


async def upload_images(
    article_id: int,
    doc: pymupdf.Document,
    book_service: BookService,
    image_service: ImageService,
) -> list[int]:
    zoom = 2.0
    matrix = pymupdf.Matrix(zoom, zoom)
    uploaded_image_ids: list[int] = []

    try:
        for page_num in range(len(doc)):
            page = doc.load_page(page_num)
            pix = page.get_pixmap(matrix=matrix, alpha=False)
            image_bytes = pix.tobytes("jpeg")
            page_type = PageType.TITLE_PAGE if page_num == 0 else PageType.ARTICLE
            image_id = await image_service.create_book_image(article_id, page_type)

            await asyncio.to_thread(
                book_service.s3_storage_client.upload_image,
                article_id,
                str(image_id.image_id),
                "raw",
                io.BytesIO(image_bytes),
                len(image_bytes),
            )
            await upload_thumbnail(
                article_id,
                image_id.image_id,
                image_bytes,
                book_service,
            )
            uploaded_image_ids.append(image_id.image_id)

        await image_service.commit_images()
        return uploaded_image_ids
    except Exception:
        for image_id in uploaded_image_ids:
            try:
                await asyncio.to_thread(
                    book_service.s3_storage_client.delete_book_image,
                    article_id,
                    str(image_id),
                )
            except Exception:
                logger.exception(
                    "Failed cleanup for uploaded image %s on article %s",
                    image_id,
                    article_id,
                )
        raise


class MagazineInfo(BaseModel):
    title: str = Field(description="the main title of the magazine")
    subtitle: str | None = Field(description="the subtitle of the magazine, if present")
    year: int = Field(description="the year of the magazine issue")
    issue_date: str = Field(description="the date of the issue or the month/season")
    language_code: str = Field(
        description="the standard code of the language of the magazine"
    )


def extract_magazine_info(magazine_page: pymupdf.Page, llm_api: LLMAdapter, model):
    messages: list[ChatCompletionMessageParam] = [
        {
            "role": "user",
            "content": f"""
                Parse the text from the title page / cover of a magazine and return a json list with an object with the information about the magazine. \n

            RAW TEXT:
            {magazine_page.get_text()}
            
            """,
        },
    ]
    try:
        result_obj = llm_api.chat_completion_structured_output(
            model=model,
            messages=messages,
            response_format=MagazineInfo,
            temperature=0.1,
        )
        result_obj = cast(MagazineInfo, result_obj)
    except Exception as e:
        print(e)
        raise e

    return result_obj


class ArticleAuthor(BaseModel):
    name: str = Field(description="Author name as printed in the article")
    role: str = Field(
        default="author", description="Role of the person in relation to the article"
    )


class ArticleInfoExtraction(BaseModel):
    title: str = Field(description="Article title")
    subtitle: str | None = Field(
        default=None, description="Article subtitle if present"
    )
    authors: list[ArticleAuthor] = Field(default_factory=list)
    keywords: list[str] = Field(
        default_factory=list, description="Topic keywords for later subject mapping"
    )
    genre: str | None = Field(default="článek", description="Genre/form candidate")
    abstract: str = Field(
        description="The summary of the article in one or two sentences"
    )


class ArticleInfo(ArticleInfoExtraction):
    has_illustrations: bool | None = Field(
        default=None, description="Whether the article contains photos or illustrations"
    )
    illustration_count: int | None = Field(
        default=None, description="number of illustrations/photos"
    )


def extract_article_info(doc: pymupdf.Document, llm_api: LLMAdapter, model):
    text = ""
    for page_index in range(1, len(doc)):
        text += "\n" + str(doc.load_page(page_index).get_text())

    messages: list[ChatCompletionMessageParam] = [
        {
            "role": "user",
            "content": f"""
                Parse the text from the magazine article and return a json list with an object with the information about the article. \n

            RAW TEXT:
            {text}
            
            """,
        },
    ]
    try:
        result_obj = llm_api.chat_completion_structured_output(
            model=model,
            messages=messages,
            response_format=ArticleInfoExtraction,
            temperature=0.1,
        )
        result_obj = cast(ArticleInfoExtraction, result_obj)
    except Exception as e:
        print(e)
        raise e

    return result_obj


async def search_ANL_catalogue(
    services: WorkflowServices,
    title: str | None,
    authors: list[str],
    year: int | None = None,
) -> list[ExistingMARCRecord]:
    def search_anl():
        with services.get_ANL_connection() as conn:
            return search_for_existing_records(
                conn,
                title=title,
                authors=authors,
                year=year,
                source="ANL",
            )

    return await search_with_timeout(
        lambda: services.with_z3950_retry(
            search_anl,
            max_retries=3,
            operation_name=f"ANL search for '{title}'",
        ),
        timeout=30,
    )


async def search_author_AUT_candidate_ids(
    services: WorkflowServices, author_name: str
) -> list[str]:
    def search_aut():
        with services.get_AUT_connection() as conn:
            records, _ = search_for_person_AUT(conn, author_name, or_surname=False)
            return records

    records = await search_with_timeout(
        lambda: services.with_z3950_retry(
            search_aut,
            max_retries=3,
            operation_name=f"AUT author search for '{author_name}'",
        ),
        timeout=20,
    )

    if not records:
        return []

    seen: set[str] = set()
    candidate_ids: list[str] = []
    for record in records:
        if record.record_id and record.record_id not in seen:
            seen.add(record.record_id)
            candidate_ids.append(record.record_id)
    return candidate_ids


async def search_authors_AUT_ids(
    services: WorkflowServices, authors: list[str]
) -> list[list[str]]:
    if not authors:
        return []

    results = await asyncio.gather(
        *(
            search_author_AUT_candidate_ids(services, author_name)
            for author_name in authors
        ),
        return_exceptions=True,
    )

    authority_ids: list[list[str]] = []
    for author_name, result in zip(authors, results):
        if isinstance(result, Exception):
            logger.error(
                "AUT search failed for author '%s': %s",
                author_name,
                result,
                exc_info=result,
            )
            authority_ids.append([])
            continue
        authority_ids.append(result)

    return authority_ids


def add_author_fields(
    data_fields: dict[str, list[MARCDataField]],
    authors: list[str],
    author_aut_ids: list[list[str]],
):
    print(f"Adding author fields for authors: {authors} with AUT IDs: {author_aut_ids}")
    if not authors:
        return

    def create_author_field(
        marc_code: str,
        field_id: str,
        author_name: str,
        authority_ids: list[str],
        repeatable: bool,
    ) -> MARCDataField:
        candidates: list[MARCFieldCandidate] = []

        baseline_candidate = MARCFieldCandidate(
            is_extracted=True,
            score=0.75,
            provenance=[
                Step(
                    kind=StepKind.EXTRACTION,
                    description=f"Autor {author_name} extrahován z textu článku.",
                ),
                Step(
                    kind=StepKind.AUTHORITY_SEARCH,
                    description="Baseline kandidát bez AUT autority.",
                ),
            ],
            MARC_representation=MARCFieldValue(
                ind1=None,
                ind2=None,
                subfields=[
                    MARCSubfield(code="a", value=author_name),
                    MARCSubfield(code="4", value="aut"),
                ],
            ),
        )
        candidates.append(baseline_candidate)

        for idx, authority_id in enumerate(authority_ids):
            score = max(0.5, 1.0 - idx * 0.01)
            (
                candidates.append(
                    MARCFieldCandidate(
                        is_extracted=True,
                        score=score,
                        provenance=[
                            Step(
                                kind=StepKind.EXTRACTION,
                                description=f"Autor {author_name} extrahován z textu článku.",
                            ),
                            Step(
                                kind=StepKind.AUTHORITY_MATCH,
                                description=f"Přiřazen AUT autoritní záznam {authority_id}.",
                            ),
                        ],
                        MARC_representation=MARCFieldValue(
                            ind1=None,
                            ind2=None,
                            subfields=[
                                MARCSubfield(code="a", value=author_name),
                                MARCSubfield(code="7", value=authority_id),
                                MARCSubfield(code="4", value="aut"),
                            ],
                        ),
                    )
                ),
            )

        return MARCDataField(
            id=field_id,
            MARC_code=marc_code,
            repeatable=repeatable,
            stage=Stage.DRAFT,
            candidates=candidates,
        )

    data_fields["100"] = [
        create_author_field(
            marc_code="100",
            field_id="100_1",
            author_name=authors[0],
            authority_ids=author_aut_ids[0] if author_aut_ids else [],
            repeatable=False,
        )
    ]

    if len(authors) > 1:
        data_fields["700"] = []
        for idx, author_name in enumerate(authors[1:], start=1):
            authority_ids = author_aut_ids[idx] if idx < len(author_aut_ids) else []
            data_fields["700"].append(
                create_author_field(
                    marc_code="700",
                    field_id=f"700_{idx}",
                    author_name=author_name,
                    authority_ids=authority_ids,
                    repeatable=True,
                )
            )


def get_number_of_images(doc: pymupdf.Document):
    non_title_doc = doc[1:]  # Exclude the first page (title page)
    return len([page for page in non_title_doc for image in page.get_images()])


def add_fields(
    data_fields: dict[str, list[MARCDataField]],
    magazine_info: MagazineInfo,
    article_info: ArticleInfo,
):
    if article_info.has_illustrations and article_info.illustration_count is not None:
        f300 = assign_f300_illustrated()
        data_fields["300"] = [f300]

        f336 = assign_f336_content_type()
        data_fields["336"] = [f336]

        f337 = assign_f337_media_type()
        data_fields["337"] = [f337]

        f338 = assign_f338_carrier_type()
        data_fields["338"] = [f338]

        f500_text = f"{article_info.illustration_count} {'fotografie' if article_info.illustration_count < 5 else 'fotografií'}"
        f500 = assign_f500_note(f500_text)

        data_fields["500"] = [f500]

        f520 = assign_f520_resume(article_info.abstract, "2")
        data_fields["520"] = [f520]

        f655 = assign_f655_genre("články", "czenas", "fd133976")
        data_fields["655"] = [f655]


def register(workflow, services: WorkflowServices):
    @workflow.task(execution_timeout=timedelta(minutes=4))
    async def article_task(input: BookRecord, ctx: Context):
        logger.info("START TASK")

        control_fields: dict[str, list[MARCControlField]] = dict()
        data_fields: dict[str, list[MARCDataField]] = dict()

        doc = load_pdf(input.book_id, services.storage)
        if doc is None:
            logger.error("COULD NOT LOAD PDF")
            return None

        async with services.db_session_scope() as db_services:
            await upload_images(
                input.book_id,
                doc,
                db_services.book_service,
                db_services.image_service,
            )

        num_images = get_number_of_images(doc)
        magazine_info = extract_magazine_info(
            doc.load_page(0), services.llm_api, services.text_model
        )
        article_info = extract_article_info(doc, services.llm_api, services.text_model)
        article_info = ArticleInfo(
            **article_info.model_dump(),
            has_illustrations=num_images > 0,
            illustration_count=num_images,
        )
        add_fields(data_fields, magazine_info, article_info)
        authors = [author.name for author in article_info.authors]
        author_aut_ids = await search_authors_AUT_ids(services, authors)
        add_author_fields(data_fields, authors, author_aut_ids)

        existing_records: list[ExistingMARCRecord] = []
        try:
            existing_records = await search_ANL_catalogue(
                services, article_info.title, authors
            )
            logger.info("Found %s existing ANL records", len(existing_records))
        except Exception as e:
            logger.error(
                "ANL catalogue search failed for article %s: %s",
                input.book_id,
                e,
                exc_info=True,
            )

        async with services.db_session_scope() as db_services:
            await db_services.book_service.update_book_metadata(
                input.book_id, article_info.title, authors, magazine_info.year
            )
            if existing_records:
                await db_services.book_service.update_existing_records(
                    input.book_id, existing_records
                )
            print(data_fields)
            select_best_candidates(data_fields)
            marc_record_json = render_MARC_json_candidates(control_fields, data_fields)

            await db_services.book_service.update_book_extracted_record(
                input.book_id, marc_record_json
            )
            await db_services.book_service.update_book_process_state(
                input.book_id,
                ProcessState.COMPLETED,
            )

    return article_task
