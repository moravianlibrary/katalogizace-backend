import logging
import io
from fastapi import (
    APIRouter,
    Query,
    Depends,
    Request,
    UploadFile,
    HTTPException,
    status,
)
from typing import Annotated
from app.object_storage.S3Client import S3Client
from app.schemas.user.user import UserInfo
from app.api.authz import (
    require_role,
)
from app.core.dependencies import get_db, get_s3_client
from app.api.auth_operations import get_current_user
from app.services.batch_service import BatchService
from app.services.book_service import BookService
from sqlalchemy.ext.asyncio import AsyncSession
from app.workflows.articles.article_workflow import article_workflow
from app.domain.enums.user import UserRole

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/articles", tags=["articles"])
MAX_IMAGES_PER_UPLOAD_REQUEST = 10


@router.post(
    "/pdf",
    dependencies=[Depends(require_role(UserRole.ADMIN))],
    status_code=status.HTTP_201_CREATED,
)
async def upload_article_pdf(
        request: Request,
        current_user: Annotated[UserInfo, Depends(get_current_user)],
        article_pdf_file: UploadFile,
        batch_id: Annotated[int, Query(description="Batch ID")],
        book_service: Annotated[BookService, Depends(BookService)],
        batch_service: Annotated[BatchService, Depends(BatchService)],
        db: Annotated[AsyncSession, Depends(get_db)],
        s3_service: Annotated[S3Client, Depends(get_s3_client)]):
    article_id: int | None = None
    uploaded_pdf_key: str | None = None
    try:
        article = await book_service.create_book(
            batch_id,
            batch_service,
            created_by=current_user.email,
            auto_commit=False,
        )
        article_id = article.book_id

        content_type = article_pdf_file.content_type
        normalized_content_type = (
            content_type.split(";", 1)[0].strip().lower() if content_type else None
        )
        if normalized_content_type not in {"application/pdf", "application/octet-stream"}:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail=f"Unsupported media type '{content_type}', expected PDF",
            )

        pdf_content = await article_pdf_file.read()
        if not pdf_content:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded PDF file is empty",
            )

        uploaded_pdf_key = s3_service.upload_pdf(
            article_id,
            io.BytesIO(pdf_content),
            len(pdf_content),
        )
        await db.commit()

        article_workflow.run_no_wait(article)
        return {"book_id": article_id, "pdf_key": uploaded_pdf_key}
    except Exception:
        await db.rollback()
        if article_id is not None and uploaded_pdf_key is not None:
            try:
                s3_service.client.delete_object(
                    Bucket=s3_service.bucket_name,
                    Key=uploaded_pdf_key,
                )
            except Exception:
                logger.exception(
                    "Failed cleanup for uploaded PDF %s on book %s",
                    uploaded_pdf_key,
                    article_id,
                )
        raise
