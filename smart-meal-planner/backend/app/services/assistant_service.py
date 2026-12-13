import re
from typing import Any, Dict, List, Optional

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.api.auth_endpoints import ActorContext
from app.core.config import settings
from app.models.all_models import (
    Deal,
    Product,
    Recipe,
    ShoppingList,
    ShoppingListItem,
    Store,
    utc_now,
)
from app.schemas import (
    AssistantChatRequest,
    AssistantChatResponse,
    ShoppingListItemRead,
)
from app.services.basket_comparison_service import (
    ensure_list_access,
    parse_bulk_lines,
)
from app.services.collaboration_service import list_event_broker
from app.services.geospatial_service import GeospatialService
from app.services.llm_service import LLMService

HELP_GUIDE = {
    "en": {
        "cart_match": "To use Cart Match, swap an item to your preferred brand or size in one store column, then click 'Cart Match' (or double-tap the store card) to sync the closest equivalent SKU across your other selected stores.",
        "checkout": "Open your shopping list and click 'Checkout Handoff' to transfer your items to Instacart, PC Express (Maxi/Provigo/No Frills/Loblaws), or Voilà (IGA), or copy the aisle-grouped list.",
        "unit_price": "Use the 'Shelf Price / Unit Price' toggle right above the store totals to switch between package shelf prices and normalized per-100g / per-100mL unit pricing.",
        "stores": "Click 'Select Stores' to pick up to 5 nearby grocery stores using either the searchable list or the interactive map pins.",
        "in_store": "Toggle 'In-Store Mode' on your shopping list for oversized tap targets, automatic aisle grouping, and offline checkoff persistence.",
        "share": "Sign in to unlock 'Share List' and invite household members with a shareable link for real-time collaborative checkoffs.",
        "default": (
            "Here is how to get started with SmartMeal:\n"
            "1. Type, paste, speak, or snap a photo of your grocery list.\n"
            "2. Select up to 5 nearby stores from the List or Map selector.\n"
            "3. Compare totals in Shelf Price or Unit Price mode, swap SKUs inline, and click 'Cart Match' to keep brands apples-to-apples.\n"
            "4. Use 'In-Store Mode' while shopping or 'Checkout Handoff' for Instacart, PC Express, or Voilà."
        ),
    },
    "fr": {
        "cart_match": "Pour utiliser Cart Match, remplacez un article par votre marque ou format préféré dans une colonne de magasin, puis cliquez sur « Cart Match » (ou appuyez deux fois sur la carte) pour synchroniser l'équivalent dans vos autres magasins.",
        "checkout": "Ouvrez votre liste d'épicerie et cliquez sur « Passer à la caisse » pour envoyer vos articles vers Instacart, PC Express (Maxi/Provigo/No Frills) ou Voilà (IGA), ou copier la liste par allée.",
        "unit_price": "Utilisez le sélecteur « Prix tablette / Prix unitaire » au-dessus des totaux pour comparer le prix par emballage ou par 100 g / 100 mL.",
        "stores": "Cliquez sur « Choisir les magasins » pour sélectionner jusqu'à 5 épiceries à proximité via la liste ou les épingles sur la carte interactive.",
        "in_store": "Activez le « Mode en magasin » pour obtenir de grands boutons faciles à cocher, le regroupement par allée et la sauvegarde hors ligne.",
        "share": "Connectez-vous pour débloquer le partage de liste en temps réel avec votre foyer via un lien d'invitation.",
        "default": (
            "Voici comment utiliser SmartMeal :\n"
            "1. Tapez, collez, dictez à la voix ou photographiez votre liste d'épicerie.\n"
            "2. Sélectionnez jusqu'à 5 magasins à proximité sur la liste ou la carte.\n"
            "3. Comparez les totaux en mode Prix tablette ou Prix unitaire, changez de produit en ligne et utilisez « Cart Match ».\n"
            "4. Activez le « Mode en magasin » sur place ou exportez vers Instacart, PC Express ou Voilà."
        ),
    },
}

DEFAULT_MEAL_TEMPLATES = {
    "bbq": ["1 kg chicken thighs", "4 burger buns", "1 lb ground beef", "1 bag salad", "1 bottle bbq sauce"],
    "taco": ["500 g ground beef", "1 pack tortillas", "200 g shredded cheese", "2 tomatoes", "1 lettuce"],
    "pasta": ["500 g pasta", "1 jar tomato sauce", "200 g mozzarella cheese", "1 onion", "1 garlic"],
    "breakfast": ["1 dozen eggs", "2 L milk", "1 bread", "454 g butter", "1 bunch bananas"],
    "default": ["500 g chicken breast", "1 kg rice", "1 broccoli", "2 L milk", "1 dozen eggs"],
}


class AssistantService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.llm = LLMService()

    @staticmethod
    def detect_language(message: str, explicit_lang: Optional[str], actor: ActorContext) -> str:
        lower = (message or "").lower()
        # Explicit mid-chat language switch detection
        if any(p in lower for p in ("en français", "in french", "parle français", "parle en français", "switch to french", "français s'il")):
            return "fr"
        if any(p in lower for p in ("in english", "en anglais", "switch to english", "speak english")):
            return "en"
        if explicit_lang in ("en", "fr"):
            return explicit_lang
        if actor.user and getattr(actor.user, "assistant_language", None) in ("en", "fr"):
            return actor.user.assistant_language
        # Heuristic French keyword check if no explicit preference
        fr_markers = ("ajoute", "liste", "rabais", "aubaine", "comment", "épicerie", "poulet", "lait", "oeufs", "crée", "commence")
        if any(m in lower for m in fr_markers):
            return "fr"
        return "en"

    async def _get_or_create_active_list(
        self,
        actor: ActorContext,
        list_id: Optional[int],
        default_name: str = "My Shopping List",
    ) -> ShoppingList:
        if list_id is not None:
            sl, _ = await ensure_list_access(self.session, list_id, actor, required_role="editor")
            return sl

        if actor.user is not None:
            stmt = (
                select(ShoppingList)
                .where(ShoppingList.owner_id == actor.user.id, ShoppingList.is_archived == False)  # noqa: E712
                .order_by(ShoppingList.updated_at.desc())
            )
        else:
            stmt = (
                select(ShoppingList)
                .where(ShoppingList.guest_session_token == actor.guest_session_token, ShoppingList.is_archived == False)  # noqa: E712
                .order_by(ShoppingList.updated_at.desc())
            )
        existing = (await self.session.execute(stmt)).scalars().first()
        if existing:
            return existing

        sl = ShoppingList(
            owner_id=actor.user.id if actor.user else None,
            guest_session_token=None if actor.user else actor.guest_session_token,
            name=default_name,
        )
        self.session.add(sl)
        await self.session.flush()
        return sl

    async def _create_named_list(
        self, actor: ActorContext, name: str
    ) -> ShoppingList:
        if actor.user is None:
            stmt = select(ShoppingList).where(
                ShoppingList.guest_session_token == actor.guest_session_token,
                ShoppingList.is_archived == False,  # noqa: E712
            )
            existing = (await self.session.execute(stmt)).scalars().all()
            if len(existing) >= settings.GUEST_MAX_ACTIVE_LISTS:
                raise HTTPException(
                    status_code=403,
                    detail={
                        "code": "ACCOUNT_REQUIRED",
                        "detail": "Create a free account to save multiple shopping lists.",
                    },
                )
        sl = ShoppingList(
            owner_id=actor.user.id if actor.user else None,
            guest_session_token=None if actor.user else actor.guest_session_token,
            name=name[:160],
        )
        self.session.add(sl)
        await self.session.commit()
        await self.session.refresh(sl)
        return sl

    async def _add_items_to_list(
        self, sl: ShoppingList, item_strings: List[str]
    ) -> List[ShoppingListItemRead]:
        added: List[ShoppingListItem] = []
        for raw in item_strings:
            for parsed in parse_bulk_lines(raw):
                item = ShoppingListItem(
                    list_id=sl.id,
                    raw_text=parsed["raw_text"],
                    normalized_name=parsed["normalized_name"],
                    quantity=parsed["quantity"],
                    unit=parsed["unit"],
                    aisle_category=parsed["aisle_category"],
                )
                self.session.add(item)
                added.append(item)
        sl.checkout_links_cache = {}
        sl.updated_at = utc_now()
        self.session.add(sl)
        await self.session.commit()
        for it in added:
            await self.session.refresh(it)
        serialized = [ShoppingListItemRead.model_validate(i) for i in added]
        if serialized:
            await list_event_broker.publish(
                sl.id,
                "item_added",
                {"items": [s.model_dump(mode="json") for s in serialized]},
            )
        return serialized

    async def handle_chat(
        self, req: AssistantChatRequest, actor: ActorContext
    ) -> AssistantChatResponse:
        lang = self.detect_language(req.message, req.language, actor)
        # Persist assistant language change when authenticated user explicitly switches mid-chat
        lower = req.message.lower()
        if actor.user is not None and any(
            p in lower for p in ("en français", "in french", "parle français", "in english", "en anglais", "switch to")
        ):
            actor.user.assistant_language = lang
            self.session.add(actor.user)
            await self.session.commit()

        actions_taken: List[Dict[str, Any]] = []
        parsed_items: List[ShoppingListItemRead] = []
        deals_out: List[Dict[str, Any]] = []
        affected_list_id: Optional[int] = req.list_id

        # 1. In-app help ("how do I...", "comment faire...")
        if re.search(r"\b(how do i|how to|help|comment faire|comment puis-je|comment utiliser|aide)\b", lower):
            topic = "default"
            if "cart match" in lower:
                topic = "cart_match"
            elif any(k in lower for k in ("checkout", "instacart", "pc express", "voila", "voilà", "caisse")):
                topic = "checkout"
            elif any(k in lower for k in ("unit price", "prix unitaire", "100g", "100ml")):
                topic = "unit_price"
            elif any(k in lower for k in ("store", "magasin", "map", "carte")):
                topic = "stores"
            elif any(k in lower for k in ("in-store", "en magasin", "aisle", "allée")):
                topic = "in_store"
            elif any(k in lower for k in ("share", "partage", "collab")):
                topic = "share"

            return AssistantChatResponse(
                reply=HELP_GUIDE[lang][topic],
                language=lang,
                intent="in_app_help",
                actions_taken=[{"action": "help", "topic": topic}],
                affected_list_id=affected_list_id,
            )

        # 2. Query local deals ("what's on sale near me?", "aubaines près de moi")
        if re.search(r"\b(on sale|deals|specials|aubaines|rabais|spéciaux|promo)\b", lower):
            postal = req.postal_code or (actor.user.postal_code if actor.user else settings.LOCAL_POSTAL_CODE)
            stmt = (
                select(Deal, Product, Store)
                .join(Product, Deal.product_id == Product.id)
                .join(Store, Deal.store_id == Store.id)
                .order_by(Deal.discount_pct.desc())
                .limit(20)
            )
            rows = (await self.session.execute(stmt)).all()
            for deal, product, store in rows:
                dist = GeospatialService.get_distance_between_postal_codes(postal, store.postal_code)
                deals_out.append({
                    "deal_id": deal.id,
                    "product": product.name,
                    "store": store.name,
                    "price": deal.price,
                    "discount_pct": deal.discount_pct,
                    "unit_price_per_100": deal.unit_price_per_100,
                    "distance_km": round(dist, 1) if dist is not None else None,
                })
            deals_out = deals_out[:8]
            if deals_out:
                summary = "; ".join(f"{d['product']} (${d['price']:.2f} @ {d['store']})" for d in deals_out[:4])
                reply = (
                    f"Voici les meilleures aubaines près de {postal} : {summary}."
                    if lang == "fr"
                    else f"Here are top deals near {postal}: {summary}."
                )
            else:
                reply = (
                    f"Aucune aubaine active trouvée près de {postal} pour le moment."
                    if lang == "fr"
                    else f"No active deals found near {postal} right now."
                )
            return AssistantChatResponse(
                reply=reply,
                language=lang,
                intent="query_deals",
                actions_taken=[{"action": "query_deals", "count": len(deals_out), "postal_code": postal}],
                affected_list_id=affected_list_id,
                deals=deals_out,
            )

        # 3. Create / start / rename list ("start a weekend BBQ list", "rename list to...")
        create_match = re.search(
            r"(?:start|create|make|new|crée|créer|commence|nouvelle)\s+(?:a|an|une|la)?\s*(.+?)\s*(?:list|liste)\b",
            req.message,
            re.IGNORECASE,
        )
        rename_match = re.search(
            r"(?:rename|renomme|renommer)\s+(?:this\s+|the\s+|cette\s+)?(?:list|liste)\s+(?:to|as|en|pour)\s+(.+)$",
            req.message,
            re.IGNORECASE,
        )
        if rename_match:
            new_name = rename_match.group(1).strip().strip("\"'")
            sl = await self._get_or_create_active_list(actor, req.list_id)
            sl.name = new_name[:160]
            sl.updated_at = utc_now()
            self.session.add(sl)
            await self.session.commit()
            affected_list_id = sl.id
            actions_taken.append({"action": "rename_list", "list_id": sl.id, "name": sl.name})
            reply = (
                f"Liste renommée en « {sl.name} »."
                if lang == "fr"
                else f"Renamed your list to '{sl.name}'."
            )
            return AssistantChatResponse(
                reply=reply,
                language=lang,
                intent="rename_list",
                actions_taken=actions_taken,
                affected_list_id=affected_list_id,
            )

        if create_match:
            raw_title = create_match.group(1).strip().strip("\"'")
            title = f"{raw_title.title()} List" if raw_title else "My Shopping List"
            sl = await self._create_named_list(actor, title)
            affected_list_id = sl.id
            actions_taken.append({"action": "create_list", "list_id": sl.id, "name": sl.name})

            # If the title mentions a meal theme like BBQ, also seed starter items when appropriate
            starter_key = next((k for k in DEFAULT_MEAL_TEMPLATES if k in raw_title.lower()), None)
            if starter_key:
                parsed_items = await self._add_items_to_list(sl, DEFAULT_MEAL_TEMPLATES[starter_key])
                actions_taken.append({"action": "add_items", "count": len(parsed_items)})

            reply = (
                f"J'ai créé votre liste « {sl.name} »" + (f" avec {len(parsed_items)} articles." if parsed_items else ".")
                if lang == "fr"
                else f"Created '{sl.name}'" + (f" with {len(parsed_items)} starter items." if parsed_items else ".")
            )
            return AssistantChatResponse(
                reply=reply,
                language=lang,
                intent="create_list",
                actions_taken=actions_taken,
                affected_list_id=affected_list_id,
                parsed_items=parsed_items,
            )

        # 4. Recipe / meal list generation ("make a taco night list", "recipe for pasta")
        if re.search(r"\b(recipe|meal|dinner|supper|recette|repas|souper)\b", lower):
            sl = await self._get_or_create_active_list(actor, req.list_id)
            affected_list_id = sl.id

            # Try DB recipes first
            rec_res = await self.session.execute(select(Recipe).limit(50))
            recipes = rec_res.scalars().all()
            matched_recipe = next(
                (r for r in recipes if any(w in r.name.lower() for w in lower.split() if len(w) > 3)),
                None,
            )
            ingredient_lines: List[str] = []
            if matched_recipe:
                import json
                try:
                    raw_ings = json.loads(matched_recipe.ingredients_json or "[]")
                    for ing in raw_ings:
                        if isinstance(ing, dict):
                            q = ing.get("quantity", "")
                            u = ing.get("unit", "")
                            nm = ing.get("item") or ing.get("name") or ""
                            ingredient_lines.append(f"{q} {u} {nm}".strip())
                        elif isinstance(ing, str):
                            ingredient_lines.append(ing)
                except Exception:
                    pass

            if not ingredient_lines:
                theme = next((k for k in DEFAULT_MEAL_TEMPLATES if k in lower), "default")
                ingredient_lines = DEFAULT_MEAL_TEMPLATES[theme]

            parsed_items = await self._add_items_to_list(sl, ingredient_lines)
            actions_taken.append({"action": "inject_recipe_items", "count": len(parsed_items), "list_id": sl.id})
            reply = (
                f"J'ai ajouté {len(parsed_items)} ingrédients à « {sl.name} »."
                if lang == "fr"
                else f"Added {len(parsed_items)} recipe ingredients to '{sl.name}'."
            )
            return AssistantChatResponse(
                reply=reply,
                language=lang,
                intent="meal_recipe_list",
                actions_taken=actions_taken,
                affected_list_id=affected_list_id,
                parsed_items=parsed_items,
            )

        # 5. Add items / paste freeform list
        add_match = re.search(
            r"^(?:add|ajoute|ajouter|put|mets|need|besoin de)\s+(.+?)(?:\s+(?:to|dans|à)\s+(?:my|the|ma|la)\s+(?:list|liste))?$",
            req.message.strip(),
            re.IGNORECASE,
        )
        raw_items_text: Optional[str] = None
        if add_match:
            raw_items_text = re.sub(r"\s+(?:and|et)\s+", ", ", add_match.group(1), flags=re.IGNORECASE)
        elif "\n" in req.message or "," in req.message:
            raw_items_text = req.message

        if raw_items_text:
            sl = await self._get_or_create_active_list(actor, req.list_id)
            affected_list_id = sl.id
            parsed_items = await self._add_items_to_list(sl, [raw_items_text])
            actions_taken.append({"action": "add_items", "count": len(parsed_items), "list_id": sl.id})
            names = ", ".join(p.raw_text for p in parsed_items)
            reply = (
                f"Ajouté à « {sl.name} » : {names}."
                if lang == "fr"
                else f"Added to '{sl.name}': {names}."
            )
            return AssistantChatResponse(
                reply=reply,
                language=lang,
                intent="add_items",
                actions_taken=actions_taken,
                affected_list_id=affected_list_id,
                parsed_items=parsed_items,
            )

        # 6. Optional LLM JSON turn or general bilingual reply
        llm_res = self.llm.chat_assistant_json(
            req.message,
            language=lang,
            context={"list_id": affected_list_id},
            history=[m.model_dump() for m in req.history],
        )
        if llm_res and isinstance(llm_res, dict) and llm_res.get("reply"):
            llm_items = llm_res.get("items") or []
            if llm_items and isinstance(llm_items, list):
                sl = await self._get_or_create_active_list(actor, req.list_id)
                affected_list_id = sl.id
                parsed_items = await self._add_items_to_list(sl, [str(x) for x in llm_items])
                actions_taken.append({"action": "add_items", "count": len(parsed_items)})
            return AssistantChatResponse(
                reply=str(llm_res["reply"]),
                language=lang,
                intent=str(llm_res.get("intent") or "general"),
                actions_taken=actions_taken,
                affected_list_id=affected_list_id,
                parsed_items=parsed_items,
            )

        # Final fallback: treat short noun phrase as an item or return helpful prompt
        if len(req.message.split()) <= 4:
            sl = await self._get_or_create_active_list(actor, req.list_id)
            affected_list_id = sl.id
            parsed_items = await self._add_items_to_list(sl, [req.message])
            actions_taken.append({"action": "add_items", "count": len(parsed_items), "list_id": sl.id})
            reply = (
                f"J'ai ajouté « {req.message.strip()} » à votre liste « {sl.name} »."
                if lang == "fr"
                else f"Added '{req.message.strip()}' to '{sl.name}'."
            )
            return AssistantChatResponse(
                reply=reply,
                language=lang,
                intent="add_items",
                actions_taken=actions_taken,
                affected_list_id=affected_list_id,
                parsed_items=parsed_items,
            )

        fallback_reply = (
            "Je peux créer des listes, ajouter des articles collés, trouver des aubaines près de chez vous ou répondre à vos questions sur l'application."
            if lang == "fr"
            else "I can create lists, add pasted grocery items, find local deals, generate meal lists, or explain how any feature works."
        )
        return AssistantChatResponse(
            reply=fallback_reply,
            language=lang,
            intent="general",
            actions_taken=actions_taken,
            affected_list_id=affected_list_id,
        )
