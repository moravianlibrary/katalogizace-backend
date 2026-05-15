from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from prometheus_fastapi_instrumentator import Instrumentator
from app.core.dependencies import get_db, get_s3_client
from sqlalchemy import text
from .routers.book import router as books_router
from .routers.batch import router as batches_router
from .routers.catalogue import router as catalogue_router
from .routers.user import router as user_router
from .routers.article import router as article_router
from app.exceptions import (
    BatchCreationError,
    BookCreationError,
    BookNotFoundError,
    BatchNotFoundError,
    BookNoImagesError,
    UserLoginError,
    WorkflowStartError,
    ImageIDNotFoundInBook,
    ImageUploadError,
    ImageTooLargeError,
    UnsupportedImageMediaTypeError,
    InvalidImageContentError,
    ImageDeleteError,
    ImageDownloadError,
    BookProcessingIncompleteError,
    CandidateNotFoundError,
    ImageNotFoundError,
    BookDeletionError,
    UserAlreadyExistsError,
    UserNotFoundError,
    UserCreationError,
    PasswordResetError,
)
import urllib3
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from .limiter import limiter
from app.logs import setup_logging
from app.core.settings import get_common_settings

setup_logging()


urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


app = FastAPI(title="Katalogizace API")
Instrumentator().instrument(app).expose(app, endpoint="/metrics")
common_settings = get_common_settings()
allowed_origins = common_settings.webapp_url_cors

origins = [origin.strip() for origin in allowed_origins.split(",")]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH", "HEAD", "TRACE", "CONNECT"],
    allow_headers=["*"],
)

app.include_router(user_router)
app.include_router(books_router)
app.include_router(batches_router)
app.include_router(catalogue_router)
app.include_router(article_router)

app.state.limiter = limiter
# https://github.com/laurentS/slowapi/issues/188#event-14620258333
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)  # type: ignore


# Global exception middleware
@app.exception_handler(BookNotFoundError)
async def book_not_found_handler(request: Request, exc: BookNotFoundError):
    return JSONResponse(
        status_code=status.HTTP_404_NOT_FOUND,
        content={"detail": str(exc)},
    )


@app.exception_handler(BookCreationError)
async def book_creation_error_handler(request: Request, exc: BookCreationError):
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": str(exc)},
    )


@app.exception_handler(BatchCreationError)
async def batch_creation_error_handler(request: Request, exc: BatchCreationError):
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": str(exc)},
    )


@app.exception_handler(BatchNotFoundError)
async def batch_not_found_handler(request: Request, exc: BatchNotFoundError):
    return JSONResponse(
        status_code=status.HTTP_404_NOT_FOUND,
        content={"detail": str(exc)},
    )


@app.exception_handler(CandidateNotFoundError)
async def candidate_not_found_handler(request: Request, exc: CandidateNotFoundError):
    return JSONResponse(
        status_code=status.HTTP_404_NOT_FOUND,
        content={"detail": str(exc)},
    )


@app.exception_handler(ImageNotFoundError)
@app.exception_handler(ImageIDNotFoundInBook)
async def image_not_found_handler(
    request: Request, exc: ImageNotFoundError | ImageIDNotFoundInBook
):
    return JSONResponse(
        status_code=status.HTTP_404_NOT_FOUND,
        content={"detail": str(exc)},
    )




@app.exception_handler(BookNoImagesError)
async def book_no_images_handler(request: Request, exc: BookNoImagesError):
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content={"detail": str(exc)},
    )


@app.exception_handler(BookProcessingIncompleteError)
async def book_processing_incomplete_handler(
    request: Request, exc: BookProcessingIncompleteError
):
    return JSONResponse(
        status_code=status.HTTP_409_CONFLICT,
        content={"detail": str(exc)},
    )


@app.exception_handler(WorkflowStartError)
async def workflow_start_error_handler(request: Request, exc: WorkflowStartError):
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": str(exc)},
    )


@app.exception_handler(ImageUploadError)
async def image_upload_error_handler(request: Request, exc: ImageUploadError):
    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    if isinstance(exc, ImageTooLargeError):
        status_code = status.HTTP_413_REQUEST_ENTITY_TOO_LARGE
    elif isinstance(exc, UnsupportedImageMediaTypeError):
        status_code = status.HTTP_415_UNSUPPORTED_MEDIA_TYPE
    elif isinstance(exc, InvalidImageContentError):
        status_code = status.HTTP_400_BAD_REQUEST

    return JSONResponse(
        status_code=status_code,
        content={"detail": str(exc)},
    )


@app.exception_handler(ImageDeleteError)
async def image_delete_error_handler(request: Request, exc: ImageDeleteError):
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": str(exc)},
    )


@app.exception_handler(ImageDownloadError)
async def image_download_error_handler(request: Request, exc: ImageDownloadError):
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": str(exc)},
    )


@app.exception_handler(BookDeletionError)
async def book_deletion_error_handler(request: Request, exc: BookDeletionError):
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": str(exc)},
    )


@app.exception_handler(UserAlreadyExistsError)
async def user_already_exists_error_handler(
    request: Request, exc: UserAlreadyExistsError
):
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content={"detail": str(exc)},
    )


@app.exception_handler(UserNotFoundError)
async def user_not_found_error_handler(request: Request, exc: UserNotFoundError):
    return JSONResponse(
        status_code=status.HTTP_404_NOT_FOUND,
        content={"detail": str(exc)},
    )


@app.exception_handler(UserLoginError)
async def user_login_error_handler(request: Request, exc: UserLoginError):
    return JSONResponse(
        status_code=status.HTTP_401_UNAUTHORIZED, content={"detail": str(exc)}
    )


@app.exception_handler(UserCreationError)
async def user_creation_error_handler(request: Request, exc: UserCreationError):
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": str(exc)},
    )


@app.exception_handler(PasswordResetError)
async def password_reset_error_handler(request: Request, exc: PasswordResetError):
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": str(exc)},
    )


# Health check endpoint
@app.get("/health")
async def health_check():
    """
    Health check endpoint for monitoring and load balancers.
    Returns 200 if the service is running.
    """
    return {"status": "healthy", "service": "katalogizace-api", "version": "0.1.0"}


@app.get("/ready")
async def readiness_check(db=Depends(get_db), s3_client=Depends(get_s3_client)):
    """
    Readiness check endpoint for Kubernetes.
    Returns 200 only if all dependencies (DB, Object Storage) are accessible.
    """
    try:
        s3_client.client.list_buckets()

        await db.execute(text("SELECT 1"))

        return {"status": "ready", "db": "connected", "s3": "connected"}
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Service not ready: {str(e)}",
        )
