from app.schemas.MARC.fields import (
    MARCControlField,
    MARCDataField,
    MARCSubfield,
    MARCFieldValue,
    MARCFieldCandidate,
)
from pydantic import BaseModel, Field
import pymupdf
import logging
import io
import asyncio
import re
from rich import print
from datetime import timedelta
from typing import cast
from hatchet_sdk import Context
from PIL import Image

from app.object_storage.S3Client import S3Client
from app.schemas.book import BookRecord
from app.services.book_service import BookService
from app.services.image_service import ImageService
from app.MARC.content_media_carrier_f336_337_338.types import (
    assign_f336_content_type,
    assign_f337_media_type,
    assign_f338_carrier_type,
)
from app.MARC.genre_f655.genre import assign_f655_genre
from app.MARC.notes_f500_520.notes import assign_f500_note, assign_f520_resume
from app.MARC.physical_description_f300.physical import (
    assign_f300_illustrated,
)
from app.workflows.books.tasks.postprocessing.render import (
    render_MARC_json_candidates,
    select_best_candidates,
)
from app.workflows.books.tasks.preprocess_images.image_utils import create_thumbnail
from app.workflows.workflow_services import WorkflowServices, LLMAdapter
from app.core.settings import get_common_settings
from app.domain.enums.workflow import ProcessState
from app.domain.enums.image import ImageCategory
from app.schemas.MARC.records import ExistingMARCRecord, ExistingMARCRecordDataField
from openai.types.chat import (
    ChatCompletionMessageParam,
)
from app.catalogue.query_records_caslin import (
    search_for_existing_records,
)
from app.catalogue.query_AUT import (
    search_for_geographical_term_AUT,
    search_for_person_AUT,
)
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
            page_type = (
                ImageCategory.TITLE_PAGE if page_num == 0 else ImageCategory.ARTICLE
            )
            image_id = await image_service.create_book_image(article_id, [page_type])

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
    subtitle: str | None = Field(
        default=None, description="the subtitle of the magazine, if present"
    )
    year: int = Field(description="the year of the magazine issue")
    issue_date: str | None = Field(
        default=None,
        description="the date of the issue, month/season or another textual issue designation",
    )
    volume: str | None = Field(
        default=None,
        description="issue volume / annual run (ročník), if explicitly present",
    )
    issue_number: str | None = Field(
        default=None,
        description="issue number (číslo), can be numeric or textual if printed that way",
    )
    language_code: str = Field(
        description="the standard code of the language of the magazine"
    )


def extract_magazine_info(magazine_page: pymupdf.Page, llm_api: LLMAdapter, model):
    messages: list[ChatCompletionMessageParam] = [
        {
            "role": "user",
            "content": f"""
                Parse the text from the title page / cover of a magazine and return a json list with an object with the information about the magazine. \n
                Focus on extracting metadata needed for MARC 773:
                - title + subtitle
                - year
                - volume (ročník), only if explicitly stated
                - issue_number (číslo), numeric or textual as printed
                - issue_date (month/season or other textual issue designation)
                - language_code (3-letter MARC language code, e.g. cze)
                If a value is not present, return null for optional fields.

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
    geography_cities: list[str] = Field(
        description="A list of names of cities mentioned in the article. Only the places that are important for the article should be here. Max 5 entries"
    )
    chronology_terms_648: list[str] = Field(
        default_factory=list,
        description=(
            "Chronological terms for MARC 648$a in Czech notation. "
            "Examples: '2007, srpen', '2007, srpen-prosinec', "
            "'2005, čtvrtletí 1.', '20. století, polovina 1.', "
            "'2023, 07.10.', '2023, . říjen 7.'."
        ),
    )
    chronology_045_code: str | None = Field(
        default=None,
        description=(
            "MARC 045$a four-character chronology code according to NK mapping "
            "(for example x6x6 for 1968, x-y- for 20.-21. století, d9g- for 1. stol. př. Kr.-3. stol. n. l.)."
        ),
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
                Also extract chronology for MARC 045 and 648:
                - chronology_terms_648: include only explicit time periods/events relevant to the article content.
                - Prefer Czech forms usable in MARC 648$a (e.g. '2007, srpen', '2007, srpen-prosinec', '2005, čtvrtletí 1.', '20. století, polovina 1.').
                - If the article contains exact day-level date(s), include them too (e.g. '2023, 07.10.' or '2023, . říjen 7.').
                - chronology_045_code: provide a 4-character MARC 045$a code for the broad real time span covered by the article content.
                - Examples for chronology_045_code: 'x6x6' (1968), 'x-y-' (20.-21. století), 'd9g-' (1. stol. př. Kr.-3. stol. n. l.).
                - If no chronology can be reliably inferred from text, return chronology_terms_648 as empty list and chronology_045_code as null.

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


def disambiguate_geography(
    llm_api: LLMAdapter,
    model: str,
    f151_fields: list[ExistingMARCRecordDataField],
    extracted_geography_term: str,
):
    messages: list[ChatCompletionMessageParam] = [
        {
            "role": "user",
            "content": f"""
                Your goal is to select the most suitable MARC geographical authority record based on the extracted geographical term (most commonly city). You will be given the MARC field 151 of all records that were found using that term. \n
                Often, the search result is too general and yields many records that are connected to the term but are irrelevant (e.g. given the name of the city, the search yields squares, streets or landmarks in that city. Or if the city is a bigger one, the search yields also the names of small towns that are in the same county.) \n
                \n

                Context: the geographical term was extracted from the article that will be automatically digitized. The goal is to assign the MARC field 651 - Subject Added Entry-Geographic Name (Repeatable) based on those extracted cities.
                Return the json with the most relevant field 151.

            Extracted geographical term:
            {extracted_geography_term}

            Result set:
                {f151_fields}
            
            """,
        },
    ]
    try:
        result_obj = llm_api.chat_completion_structured_output(
            model=model,
            messages=messages,
            response_format=ExistingMARCRecordDataField,
            temperature=0.1,
        )
        result_obj = cast(ExistingMARCRecordDataField, result_obj)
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


async def search_geographical_term_AUT(
    services: WorkflowServices, geographical_term: str
) -> list[ExistingMARCRecord]:
    def search_AUT():
        with services.get_AUT_connection() as conn:
            return search_for_geographical_term_AUT(conn, geographical_term)

    return await search_with_timeout(
        lambda: services.with_z3950_retry(
            search_AUT,
            max_retries=3,
            operation_name=f"AUT search for geographical term: '{geographical_term}'",
        )
    )


async def search_author_AUT_candidate(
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
            search_author_AUT_candidate(services, author_name)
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


def count_non_filing_characters(title: str) -> str:
    title = title.strip()
    if not title:
        return "0"

    common_articles = [
        "the ",
        "a ",
        "an ",
        "der ",
        "die ",
        "das ",
        "le ",
        "la ",
        "les ",
        "un ",
        "une ",
    ]
    title_lower = title.lower()
    for article in common_articles:
        if title_lower.startswith(article):
            return str(len(article))

    if len(title) >= 2 and title_lower[1] == "'":
        return "2"

    return "0"


def create_f245_title(
    title: str,
    subtitle: str | None,
    authors: list[str],
) -> MARCDataField:
    cleaned_title = title.strip()
    cleaned_subtitle = subtitle.strip() if subtitle else None
    cleaned_authors = [
        author.strip() for author in authors if author and author.strip()
    ]

    subfields: list[MARCSubfield] = [MARCSubfield(code="a", value=cleaned_title)]

    if cleaned_subtitle:
        subfields[0].value = f"{cleaned_title} :"
        subfields.append(MARCSubfield(code="b", value=cleaned_subtitle))

    if cleaned_authors:
        if cleaned_subtitle:
            subfields[-1].value = f"{subfields[-1].value} /"
        else:
            subfields[0].value = f"{subfields[0].value} /"
        subfields.append(MARCSubfield(code="c", value=", ".join(cleaned_authors)))

    candidate = MARCFieldCandidate(
        is_extracted=True,
        score=0.75,
        provenance=[
            Step(
                kind=StepKind.EXTRACTION,
                description=f"Název článku '{cleaned_title}' extrahován z textu článku.",
            ),
            Step(
                kind=StepKind.ASSIGNMENT,
                description=f"Přiřazení MARC pole 245 pro název článku '{cleaned_title}'.",
            ),
        ],
        MARC_representation=MARCFieldValue(
            ind1="1" if cleaned_authors else "0",
            ind2=count_non_filing_characters(cleaned_title),
            subfields=subfields,
        ),
    )

    return MARCDataField(
        id="245_1",
        MARC_code="245",
        repeatable=False,
        stage=Stage.DRAFT,
        candidates=[candidate],
    )


def create_f651_geography(
    geography_f151_field: ExistingMARCRecordDataField, extracted_geographical_term: str
) -> MARCDataField | None:
    if len(geography_f151_field.subfields) != 2:
        return None

    candidate = MARCFieldCandidate(
        is_extracted=False,
        score=0.75,
        provenance=[
            Step(
                kind=StepKind.EXTRACTION,
                description=f"Geografický údaj {extracted_geographical_term} extrahován z textu článku",
            ),
            Step(
                kind=StepKind.AUTHORITY_SEARCH,
                description=f"Vyhledávání '{extracted_geographical_term}' v databázi geografických autorit.",
            ),
        ],
        MARC_representation=MARCFieldValue(
            ind1="1", ind2="7", subfields=geography_f151_field.subfields
        ),
    )
    return MARCDataField(
        id=f"{geography_f151_field.subfields[1].value}",
        MARC_code="245",
        repeatable=True,
        stage=Stage.DRAFT,
        candidates=[candidate],
    )


def _clean_optional_text(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    return cleaned


def _dedupe_ordered(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        normalized = value.strip()
        if not normalized:
            continue
        key = normalized.casefold()
        if key in seen:
            continue
        seen.add(key)
        result.append(normalized)
    return result


def _is_bc_term(term: str) -> bool:
    lowered = term.lower()
    return (
        "př. kr" in lowered
        or "př.kr" in lowered
        or "př n. l." in lowered
        or "př. n. l." in lowered
        or "před naším letopočtem" in lowered
    )


def _normalize_045_code(value: str | None) -> str | None:
    cleaned = _clean_optional_text(value)
    if cleaned is None:
        return None
    normalized = re.sub(r"\s+", "", cleaned.lower())
    if re.fullmatch(r"[a-z][0-9-][a-z][0-9-]", normalized):
        return normalized
    return None


def _ad_century_letter(century: int) -> str | None:
    if not 1 <= century <= 21:
        return None
    return chr(ord("e") + (century - 1))


def _ad_year_to_pair(year: int) -> str | None:
    if year < 1:
        return None
    century = ((year - 1) // 100) + 1
    letter = _ad_century_letter(century)
    if letter is None:
        return None
    decade = (year % 100) // 10
    return f"{letter}{decade}"


def _ad_century_to_pair(century: int) -> str | None:
    letter = _ad_century_letter(century)
    if letter is None:
        return None
    return f"{letter}-"


def _bc_century_to_pair(century: int) -> str | None:
    if century <= 0:
        return None

    highest_year = century * 100 - 1
    if highest_year >= 3000:
        return "a0"

    if 2000 <= highest_year <= 2999:
        digit = (2999 - highest_year) // 100
        return f"b{digit}"

    if 1000 <= highest_year <= 1999:
        digit = (1999 - highest_year) // 100
        return f"c{digit}"

    if 1 <= highest_year <= 999:
        digit = (999 - highest_year) // 100
        return f"d{digit}"

    return None


def _parse_century_term_to_span(term: str) -> tuple[str, str, int, int] | None:
    normalized = term.lower()
    is_bc = _is_bc_term(normalized)

    range_match = re.search(
        r"(\d{1,2})\.\s*(?:-|–|—|/|až)\s*(\d{1,2})\.\s*stolet",
        normalized,
    )
    if range_match:
        left = int(range_match.group(1))
        right = int(range_match.group(2))
        start_century = max(left, right) if is_bc else min(left, right)
        end_century = min(left, right) if is_bc else max(left, right)

        if is_bc:
            start_pair = _bc_century_to_pair(start_century)
            end_pair = _bc_century_to_pair(end_century)
            if start_pair is None or end_pair is None:
                return None
            lower_bound = -(start_century * 100)
            upper_bound = -(end_century * 100 - 99)
            return start_pair, end_pair, lower_bound, upper_bound

        start_pair = _ad_century_to_pair(start_century)
        end_pair = _ad_century_to_pair(end_century)
        if start_pair is None or end_pair is None:
            return None
        lower_bound = (start_century - 1) * 100
        upper_bound = end_century * 100 - 1
        return start_pair, end_pair, lower_bound, upper_bound

    single_match = re.search(r"(\d{1,2})\.\s*stolet", normalized)
    if not single_match:
        return None

    century = int(single_match.group(1))
    if is_bc:
        pair = _bc_century_to_pair(century)
        if pair is None:
            return None
        lower_bound = -(century * 100)
        upper_bound = -(century * 100 - 99)
        return pair, pair, lower_bound, upper_bound

    pair = _ad_century_to_pair(century)
    if pair is None:
        return None
    lower_bound = (century - 1) * 100
    upper_bound = century * 100 - 1
    return pair, pair, lower_bound, upper_bound


def _parse_year_term_to_span(term: str) -> tuple[str, str, int, int] | None:
    years = [int(match) for match in re.findall(r"\b([12]\d{3})\b", term)]
    if not years:
        return None

    first = min(years)
    last = max(years)
    start_pair = _ad_year_to_pair(first)
    end_pair = _ad_year_to_pair(last)
    if start_pair is None or end_pair is None:
        return None
    return start_pair, end_pair, first, last


def _infer_045_code(chronology_terms: list[str]) -> str | None:
    if not chronology_terms:
        return None

    spans: list[tuple[str, str, int, int]] = []
    for term in chronology_terms:
        parsed = _parse_century_term_to_span(term) or _parse_year_term_to_span(term)
        if parsed:
            spans.append(parsed)

    if not spans:
        return None

    start_pair, _, _, _ = min(spans, key=lambda item: item[2])
    _, end_pair, _, _ = max(spans, key=lambda item: item[3])
    return f"{start_pair}{end_pair}"


def create_f045_chronology(article_info: ArticleInfo) -> MARCDataField | None:
    chronology_terms = _dedupe_ordered(article_info.chronology_terms_648)
    extracted_code = _normalize_045_code(article_info.chronology_045_code)
    code = extracted_code or _infer_045_code(chronology_terms)
    if code is None:
        return None

    candidate = MARCFieldCandidate(
        is_extracted=True,
        score=0.75,
        provenance=[
            Step(
                kind=StepKind.EXTRACTION,
                description="Chronologické údaje extrahovány z textu článku.",
            ),
            Step(
                kind=StepKind.ASSIGNMENT,
                description=f"Přiřazení MARC pole 045 se subpolem $a={code}.",
            ),
        ],
        MARC_representation=MARCFieldValue(
            ind1=" ",
            ind2=" ",
            subfields=[MARCSubfield(code="a", value=code)],
        ),
    )

    return MARCDataField(
        id="045_1",
        MARC_code="045",
        repeatable=False,
        stage=Stage.DRAFT,
        candidates=[candidate],
    )


def create_f648_chronology(article_info: ArticleInfo) -> list[MARCDataField]:
    chronology_terms = _dedupe_ordered(article_info.chronology_terms_648)
    result: list[MARCDataField] = []

    for idx, chronology_term in enumerate(chronology_terms, start=1):
        candidate = MARCFieldCandidate(
            is_extracted=True,
            score=0.75,
            provenance=[
                Step(
                    kind=StepKind.EXTRACTION,
                    description=(
                        f"Chronologický údaj '{chronology_term}' extrahován z textu článku."
                    ),
                ),
                Step(
                    kind=StepKind.ASSIGNMENT,
                    description="Přiřazení MARC pole 648 se zdrojem v lokálním tezauru.",
                ),
            ],
            MARC_representation=MARCFieldValue(
                ind1=" ",
                ind2="4",
                subfields=[MARCSubfield(code="a", value=chronology_term)],
            ),
        )

        result.append(
            MARCDataField(
                id=f"648_{idx}",
                MARC_code="648",
                repeatable=True,
                stage=Stage.DRAFT,
                candidates=[candidate],
            )
        )

    return result


def _compose_host_title(magazine_info: MagazineInfo) -> str:
    title = magazine_info.title.strip()
    subtitle = _clean_optional_text(magazine_info.subtitle)
    if subtitle:
        return f"{title} : {subtitle}"
    return title


def _compose_773_g(magazine_info: MagazineInfo) -> str:
    volume = _clean_optional_text(magazine_info.volume)
    issue_number = _clean_optional_text(magazine_info.issue_number)
    issue_date = _clean_optional_text(magazine_info.issue_date)

    parts: list[str] = []
    if volume:
        parts.append(f"Ročník {volume}")

    if issue_number and issue_date:
        lowered_issue_number = issue_number.lower()
        lowered_issue_date = issue_date.lower()
        if lowered_issue_date in lowered_issue_number:
            parts.append(f"číslo {issue_number}")
        else:
            parts.append(f"číslo {issue_number} ({issue_date})")
    elif issue_number:
        parts.append(f"číslo {issue_number}")
    elif issue_date:
        parts.append(f"číslo {issue_date}")

    if parts:
        return f"{', '.join(parts)} ({magazine_info.year})"
    return str(magazine_info.year)


def _compose_773_q(magazine_info: MagazineInfo) -> str:
    volume = _clean_optional_text(magazine_info.volume) or str(magazine_info.year)
    issue_part = (
        _clean_optional_text(magazine_info.issue_number)
        or _clean_optional_text(magazine_info.issue_date)
        or "neuvedeno"
    )
    return f"{volume}:{issue_part}"


def create_f773_host_item(magazine_info: MagazineInfo) -> MARCDataField:
    host_title = _compose_host_title(magazine_info)
    g_value = _compose_773_g(magazine_info)
    q_value = _compose_773_q(magazine_info)
    year_value = str(magazine_info.year)

    candidate = MARCFieldCandidate(
        is_extracted=True,
        score=0.8,
        provenance=[
            Step(
                kind=StepKind.EXTRACTION,
                description=(
                    "Údaje o hostitelském periodiku extrahovány z titulní strany."
                ),
            ),
            Step(
                kind=StepKind.ASSIGNMENT,
                description=(
                    "Přiřazení MARC pole 773 ($t, $g, $q, $9) pro hostitelský zdroj."
                ),
            ),
        ],
        MARC_representation=MARCFieldValue(
            ind1="0",
            ind2=" ",
            subfields=[
                MARCSubfield(code="t", value=host_title),
                MARCSubfield(code="g", value=g_value),
                MARCSubfield(code="q", value=q_value),
                MARCSubfield(code="9", value=year_value),
            ],
        ),
    )

    return MARCDataField(
        id="773_1",
        MARC_code="773",
        repeatable=False,
        stage=Stage.DRAFT,
        candidates=[candidate],
    )


def add_fields(
    data_fields: dict[str, list[MARCDataField]],
    magazine_info: MagazineInfo,
    article_info: ArticleInfo,
    authors: list[str],
    geography_f151_fields: list[tuple[ExistingMARCRecordDataField, str]],
):
    f245 = create_f245_title(article_info.title, article_info.subtitle, authors)
    data_fields["245"] = [f245]

    f336 = assign_f336_content_type()
    data_fields["336"] = [f336]

    f337 = assign_f337_media_type()
    data_fields["337"] = [f337]

    f338 = assign_f338_carrier_type()
    data_fields["338"] = [f338]

    f520 = assign_f520_resume(article_info.abstract, "2")
    data_fields["520"] = [f520]

    data_fields["651"] = []
    for geography_f151, raw_term in geography_f151_fields:
        f651 = create_f651_geography(geography_f151, raw_term)
        if f651:
            data_fields["651"].append(f651)

    f045 = create_f045_chronology(article_info)
    if f045:
        data_fields["045"] = [f045]

    f648_fields = create_f648_chronology(article_info)
    if f648_fields:
        data_fields["648"] = f648_fields

    f655 = assign_f655_genre("články", "czenas", "fd133976")
    data_fields["655"] = [f655]

    f773 = create_f773_host_item(magazine_info)
    data_fields["773"] = [f773]

    if article_info.has_illustrations and article_info.illustration_count is not None:
        f300 = assign_f300_illustrated()
        data_fields["300"] = [f300]

        f500_text = f"{article_info.illustration_count} {'fotografie' if article_info.illustration_count < 5 else 'fotografií'}"
        f500 = assign_f500_note(f500_text)

        data_fields["500"] = [f500]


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
        geography_f151_fields = []
        for geographical_term in article_info.geography_cities:
            geographical_records, query = await search_geographical_term_AUT(
                services, geographical_term
            )

            f151_values = []
            for record in geographical_records:
                filtered = list(
                    filter(lambda field: field.tag == "151", record.data_fields)
                )
                if filtered and len(filtered) == 1:
                    f151_values.append(filtered[0])

            best_f151 = disambiguate_geography(
                services.llm_api, services.text_model, f151_values, geographical_term
            )
            geography_f151_fields.append((best_f151, geographical_term))

        authors = [author.name for author in article_info.authors]
        add_fields(
            data_fields, magazine_info, article_info, authors, geography_f151_fields
        )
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
