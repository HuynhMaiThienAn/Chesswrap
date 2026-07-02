from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.components.wrapped.router import router as wrapped_router

app = FastAPI(
    title="Chesswrap API",
    description="Asynchronous backend analysis engine for Chess.com and Lichess Wrapped stats.",
    version="2.0.0"
)

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register routers
app.include_router(wrapped_router, prefix="/api/v1")

@app.get("/health")
async def health_check():
    """
    Standard health check endpoint to verify backend status.
    """
    return {
        "status": "healthy",
        "environment": settings.ENVIRONMENT
    }

