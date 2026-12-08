from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.deps import get_chat
from app.schemas.chat import ChatRequest, ChatResponse, ConfirmRequest
from app.services.chat import ChatService

router = APIRouter(tags=["chat"])

Chat = Annotated[ChatService, Depends(get_chat)]


@router.post("/chat", response_model=ChatResponse, response_model_exclude_none=True)
async def chat(body: ChatRequest, service: Chat) -> ChatResponse:
    return await service.handle(body.conversation_id, body.message)


@router.post("/chat/confirm", response_model=ChatResponse, response_model_exclude_none=True)
async def confirm(body: ConfirmRequest, service: Chat) -> ChatResponse:
    return await service.confirm(body.conversation_id, body.confirmation_id, body.confirmed)
