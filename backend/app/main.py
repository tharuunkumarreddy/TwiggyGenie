from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .api import router
from .mcp_server import mcp, mcp_app
from .seed import seed
from .services import DomainError


@asynccontextmanager
async def lifespan(_: FastAPI):
    seed()
    async with mcp.session_manager.run():
        yield


app = FastAPI(title="Twiggy Commerce API", lifespan=lifespan)
app.include_router(router)


@app.exception_handler(DomainError)
def domain_error(_: Request, error: DomainError):
    return JSONResponse({"detail": str(error)}, status_code=400)


@app.get("/health")
def health():
    return {"ok": True}


# Mounted last so the routes above take priority. Serves /mcp.
app.mount("/", mcp_app)
