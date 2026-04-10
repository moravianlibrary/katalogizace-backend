from app.schemas.workflow.image import PageType
from pydantic import BaseModel, Field
import pymupdf
import logging
import io
import asyncio
from datetime import timedelta
from typing import cast, Optional
from hatchet_sdk import Context
from PIL import Image

from app.object_storage.S3Client import S3Client
from app.schemas.book import BookRecord
from app.services.book_service import BookService
from app.services.image_service import ImageService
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
            image_id = await image_service.create_book_image(
                article_id, page_type
            )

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
    language_code: str = Field(description="the standard code of the language of the magazine")

def extract_magazine_info(magazine_page: pymupdf.Page, llm_api: LLMAdapter, model):
    messages: list[ChatCompletionMessageParam] = [
        {
            "role": "user",
            "content": f"""
                Parse the text from the title page / cover of a magazine and return a json list with an object with the information about the magazine. \n

            RAW TEXT:
            {magazine_page.get_text()}
            
            """ 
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
    role: str = Field(default="author", description="Role of the person in relation to the article")


class ArticleInfoExtraction(BaseModel):
    title: str = Field(description="Article title")
    subtitle: Optional[str] = Field(default=None, description="Article subtitle if present")
    authors: list[ArticleAuthor] = Field(default_factory=list)
    keywords:list[str] = Field(default_factory=list, description="Topic keywords for later subject mapping")
    genre: Optional[str] = Field(default="článek", description="Genre/form candidate")
    abstract: str = Field(description="The summary of the article in a single sentence")

class ArticleInfo(ArticleInfoExtraction):
    has_illustrations: Optional[bool] = Field(default=None, description="Whether the article contains photos or illustrations")
    illustration_count: Optional[int] = Field(default=None, description="number of illustrations/photos")


def extract_article_info(doc: pymupdf.Document, llm_api: LLMAdapter, model):
    text = ""
    for page_index in range(1, len(doc)):
        text += ("\n" + str(doc.load_page(page_index).get_text()))

    messages: list[ChatCompletionMessageParam] = [
        {
            "role": "user",
            "content": f"""
                Parse the text from the magazine article and return a json list with an object with the information about the article. \n

            RAW TEXT:
            {text}
            
            """ 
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


async def search_anl_catalogue(
    services: WorkflowServices,
    title: Optional[str],
    authors: list[str],
    year: Optional[int],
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


def register(workflow, services: WorkflowServices):
    @workflow.task(execution_timeout=timedelta(minutes=4))
    async def article_task(input: BookRecord, ctx: Context):
        logger.info("START TASK")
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
        
        magazine_info = extract_magazine_info(doc.load_page(0), services.llm_api, services.text_model)
        article_info = extract_article_info(doc, services.llm_api, services.text_model)
        authors = [author.name for author in article_info.authors]
        title_with_subtitle = article_info.title
        if article_info.subtitle:
            title_with_subtitle = f"{article_info.title} {article_info.subtitle}"

        existing_records: list[ExistingMARCRecord] = []
        try:
            logger.info(
                "Searching ANL catalogue: title='%s', authors=%s, year=%s",
                title_with_subtitle,
                authors,
                magazine_info.year,
            )
            existing_records = await search_anl_catalogue(
                services,
                title_with_subtitle,
                authors,
                magazine_info.year,
            )
            if not existing_records and article_info.subtitle:
                logger.info(
                    "No ANL records found with subtitle, retrying with title only: '%s'",
                    article_info.title,
                )
                existing_records = await search_anl_catalogue(
                    services,
                    article_info.title,
                    authors,
                    magazine_info.year,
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
            minimal_marc_record = build_minimal_marc_scaffold(article_info.title)
            await db_services.book_service.update_book_extracted_record(
                input.book_id,
                minimal_marc_record,
            )
            await db_services.book_service.update_book_process_state(
                input.book_id,
                ProcessState.COMPLETED,
            )
    return article_task
