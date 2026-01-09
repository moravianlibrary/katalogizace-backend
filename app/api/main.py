from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from .deps import get_db, get_minio_client, lifespan
from .routers.book import router as books_router
from .routers.batch import router as batches_router
from .routers.catalogue import router as catalogue_router
from .routers.user import router as user_router
from .routers.admin import router as admin_router
import urllib3
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from .limiter import limiter
import os

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


app = FastAPI(title="Katalogizace API", lifespan=lifespan)

allowed_origins = os.getenv("WEBAPP_URL_CORS", "*")
if allowed_origins == "*":
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"],
        allow_headers=["*"],
    )
else:
    origins = [origin.strip() for origin in allowed_origins.split(",")]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"],
        allow_headers=["*"],
    )

app.include_router(user_router)
app.include_router(books_router)
app.include_router(batches_router)
app.include_router(catalogue_router)
app.include_router(admin_router)

app.state.limiter = limiter
# https://github.com/laurentS/slowapi/issues/188#event-14620258333
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)  # type: ignore


@app.get("/health")
async def health_check():
    """
    Health check endpoint for monitoring and load balancers.
    Returns 200 if the service is running.
    """
    return {"status": "healthy", "service": "katalogizace-api", "version": "0.1.0"}


@app.get("/ready")
async def readiness_check(db=Depends(get_db), minio_client=Depends(get_minio_client)):
    """
    Readiness check endpoint for Kubernetes.
    Returns 200 only if all dependencies (DB, MinIO) are accessible.
    """
    try:
        await db.command("ping")

        minio_client.client.list_buckets()

        return {"status": "ready", "mongodb": "connected", "minio": "connected"}
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Service not ready: {str(e)}",
        )
