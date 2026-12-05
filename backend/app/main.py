from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.intelligence import router as intelligence_router
from app.api.memory import router as memory_router
from app.database import engine
from app.database import Base


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="Project Echo Memory and Graph API",
    version="1.0.0",
    lifespan=lifespan,
)
app.include_router(memory_router)
app.include_router(intelligence_router)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}
