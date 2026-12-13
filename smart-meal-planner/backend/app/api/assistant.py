from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.auth_endpoints import ActorContext, get_actor_context
from app.api.flyer_upload import ALLOWED_EXTENSIONS, MAX_FILE_SIZE, convert_pdf_to_image
from app.core.db import get_async_session
from app.models.all_models import ShoppingListItem, utc_now
from app.schemas import (
    AssistantChatRequest,
    AssistantChatResponse,
    PhotoImportResponse,
    ShoppingListItemRead,
)
from app.services.assistant_service import AssistantService
from app.services.basket_comparison_service import (
    BasketComparisonService,
    ensure_list_access,
    parse_raw_item_text,
)
from app.services.collaboration_service import list_event_broker
from app.services.llm_service import LLMService

router = APIRouter()


@router.post("/assistant/chat", response_model=AssistantChatResponse)
async def assistant_chat(
    payload: AssistantChatRequest,
    actor: ActorContext = Depends(get_actor_context),
    session: AsyncSession = Depends(get_async_session),
):
    """Conversational AI list builder, deal finder, recipe injector, and in-app help."""
    service = AssistantService(session)
    return await service.handle_chat(payload, actor)


@router.post("/lists/{list_id}/import-photo", response_model=PhotoImportResponse)
async def import_photo_to_list(
    list_id: int,
    file: UploadFile = File(..., description="Photo or PDF of a grocery list"),
    language: Optional[str] = Form(None),
    run_compare: bool = Form(True),
    actor: ActorContext = Depends(get_actor_context),
    session: AsyncSession = Depends(get_async_session),
):
    """
    Extract grocery items from a handwritten/printed list photo or PDF using vision LLM
    and add them to `list_id`, optionally returning an updated basket comparison.
    """
    sl, _ = await ensure_list_access(session, list_id, actor, required_role="editor")

    filename = file.filename or "upload.jpg"
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
        )

    content = await file.read()
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=400,
            detail=f"File too large. Maximum size: {MAX_FILE_SIZE // (1024 * 1024)}MB",
        )
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")

    content_type = file.content_type or "image/jpeg"
    if ext == ".pdf":
        content, content_type = await convert_pdf_to_image(content)

    effective_lang = language or (actor.user.assistant_language if actor.user else "en")
    llm = LLMService()
    raw_lines = llm.extract_shopping_items_from_image(content, content_type, language=effective_lang)

    added: List[ShoppingListItem] = []
    warnings: List[str] = []
    if not raw_lines:
        warnings.append("No items could be recognized in the image.")
    else:
        for line in raw_lines:
            parsed = parse_raw_item_text(line)
            item = ShoppingListItem(
                list_id=sl.id,
                raw_text=parsed["raw_text"],
                normalized_name=parsed["normalized_name"],
                quantity=parsed["quantity"],
                unit=parsed["unit"],
                aisle_category=parsed["aisle_category"],
            )
            session.add(item)
            added.append(item)
        sl.checkout_links_cache = {}
        sl.updated_at = utc_now()
        session.add(sl)
        await session.commit()
        for it in added:
            await session.refresh(it)

    items_read = [ShoppingListItemRead.model_validate(i) for i in added]
    if items_read:
        await list_event_broker.publish(
            sl.id,
            "item_added",
            {"items": [i.model_dump(mode="json") for i in items_read], "source": "photo"},
        )

    comparison = None
    if run_compare:
        comp_service = BasketComparisonService(session)
        comparison = await comp_service.compare_list(sl, user=actor.user)

    return PhotoImportResponse(
        list_id=sl.id,
        items_added=items_read,
        comparison=comparison,
        warnings=warnings,
    )
