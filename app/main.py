from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from app.database import Base, engine
from app.routers import assets, analyze

app = FastAPI(
    title="DarkAtlas Asset Management API",
    description="Attack Surface Monitoring — Asset ingestion, lifecycle, and AI-powered analysis.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup():
    Base.metadata.create_all(bind=engine)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error", "type": type(exc).__name__},
    )


app.include_router(assets.router)
app.include_router(analyze.router)


@app.get("/health", tags=["health"])
def health():
    return {"status": "ok"}
