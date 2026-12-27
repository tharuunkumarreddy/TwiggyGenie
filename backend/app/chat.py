import json
import logging

from fastapi import APIRouter, Depends, Header
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from . import agent, llm
from .api import current_user
from .auth import bearer_token
from .models import User

router = APIRouter(prefix="/api/chat")
log = logging.getLogger(__name__)


class Message(BaseModel):
    message: str = Field(min_length=1, max_length=1000)


@router.post("")
async def chat(body: Message, user: User = Depends(current_user), authorization: str = Header()):
    """Server-sent events: text, tool_call, tool_result, preview, order, error."""
    async def events():
        try:
            async for event in agent.run(user, bearer_token(authorization), body.message):
                yield f"data: {json.dumps(event)}\n\n"
        except llm.LLMError as error:
            yield f"data: {json.dumps({'type': 'error', 'text': str(error)})}\n\n"
        except Exception:
            log.exception("chat failed")
            yield f"data: {json.dumps({'type': 'error', 'text': 'Something went wrong. Please try again.'})}\n\n"
    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@router.delete("")
def clear(user: User = Depends(current_user)):
    agent.reset(user.id)
    return {"ok": True}
