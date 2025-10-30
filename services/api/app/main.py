from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware

from .deps import get_db, get_minio_client, lifespan
from .routers.books import router as books_router
from .routers.batches import router as batches_router
from .routers.catalogue import router as catalogue_router
import urllib3
from dotenv import load_dotenv
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from .routers.limiter import limiter

load_dotenv("../../.env_local")


urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

allow_origin_regex = r"http://(localhost|127\.0\.0\.1)(:\d+)?"
# origins = ["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:4200"]

app = FastAPI(lifespan=lifespan)

app.include_router(books_router)
app.include_router(batches_router)
app.include_router(catalogue_router)

app.add_middleware(
    CORSMiddleware,
    # allow_origins=origins,
    allow_origin_regex=allow_origin_regex,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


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
        # Check MongoDB connection
        await db.command("ping")

        # Check MinIO connection
        minio_client.client.list_buckets()

        return {"status": "ready", "mongodb": "connected", "minio": "connected"}
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Service not ready: {str(e)}",
        )
