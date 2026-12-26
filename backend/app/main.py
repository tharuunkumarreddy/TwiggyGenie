from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .api import router
from .seed import seed
from .services import DomainError


@asynccontextmanager
async def lifespan(_: FastAPI):
    seed()
    yield


app = FastAPI(title="Twiggy Commerce API", lifespan=lifespan)
app.include_router(router)


@app.exception_handler(DomainError)
def domain_error(_: Request, error: DomainError):
    return JSONResponse({"detail": str(error)}, status_code=400)


@app.get("/health")
def health():
    return {"ok": True}
