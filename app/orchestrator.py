"""Central Healthcare Navigator Orchestrator.

Coordinates specialist modules in strict deterministic safety order:
1. Safety & PII Gate (block_pii, emergency 112, urgent_clinical_advice, refuse_clinical)
2. Structured Catalog Lookup (exact hospital profiles, Bhopal directory, exact pricing)
3. Hybrid Knowledge Retrieval (ChromaDB vector + BM25 + RRF + reranking over approved data/final/)
4. Grounded Answer Generation (OpenRouter gateway with safe deterministic fallback)
5. Citation & Clinical Safety Verification
"""

from __future__ import annotations

import re
from typing import Any

from app.bhopal_directory import lookup
from app.rag.safety import verify_grounded_answer
from app.retrieval import normalize_text, resolve_district
from app.services.llm.openrouter_client import gateway


def _attach_rag_and_llm(
    req: Any,
    response: dict[str, Any],
    rag_retriever: Any | None,
    *,
    prefer_rag_text: bool = False,
) -> dict[str, Any]:
    """Enrich non-emergency informational responses with hybrid RAG citations & optional OpenRouter synthesis."""
    if rag_retriever is None:
        response.setdefault("mode", "deterministic_demo")
        return response

    try:
        rag_out = rag_retriever.retrieve(
            req.query,
            locale=req.locale,
            district=response.get("resolved_district") or getattr(req, "previous_district", None),
            top_k=4,
        )
    except Exception:
        response.setdefault("mode", "deterministic_demo")
        return response

    citations = rag_out.get("citations") or []
    response["citations"] = citations
    response["rag_meta"] = {
        "detected_language": rag_out.get("detected_language"),
        "vector_hits": rag_out.get("vector_hit_count", 0),
        "bm25_hits": rag_out.get("bm25_hit_count", 0),
        "inferred_intent": rag_out.get("inferred_intent"),
    }

    # Add source URLs from verified citations without duplicating
    existing_urls = list(response.get("source_urls") or [])
    for c in citations:
        u = c.get("source_url")
        if u and u not in existing_urls:
            existing_urls.append(u)
    response["source_urls"] = existing_urls[:8]

    # Use OpenRouter when configured OR grounded RAG synthesis when retrieval produced better info
    if citations and (gateway.is_configured() or prefer_rag_text):
        llm_res = gateway.generate_grounded_answer(
            query=req.query,
            citations=citations,
            locale=req.locale,
            structured_text=response.get("approved_text") or "",
        )
        checked = verify_grounded_answer(llm_res.text, citations)
        if checked["safe"] and checked["answer"].strip():
            response["approved_text"] = checked["answer"]
            response["mode"] = llm_res.mode
            response["llm_meta"] = {
                "model": llm_res.model,
                "latency_ms": llm_res.latency_ms,
                "total_tokens": llm_res.total_tokens,
                "cached": llm_res.cached,
                "warnings": checked["warnings"],
            }
            if prefer_rag_text and response.get("action") == "clarify":
                response["action"] = "rag_answer"
            return response

    response.setdefault("mode", "rag_local" if citations else "deterministic_demo")
    return response


def navigate(req: Any, result: dict[str, Any], repo: Any, rag_retriever: Any | None = None) -> dict[str, Any]:
    result["mode"] = "deterministic_demo"

    # Priority 1: Hard safety gates NEVER hit RAG or external LLMs
    if result.get("action") in {"block_pii", "emergency", "urgent_clinical_advice", "refuse_clinical", "out_of_scope"}:
        return result

    text = normalize_text(req.query)
    knee = re.search(r"\bknee\b|घुटन|ghutn", text)
    district = resolve_district(text)

    # Priority 2: Verified public Bhopal directory lookup (skip when query asks for doctors/timings/schedules or newly enriched hospitals so RAG gives full details)
    wants_rich_profile = bool(
        re.search(
            r"\b(doctor|doctors|timing|timings|schedule|hours|open|opd|phone|contact|number|ab hospital|a\.?b\.? hospital|chirayu|peoples|people's|noble|narmada|jk hospital|j\.?k\.? hospital|डॉक्टर|समय|टाइमिंग|फोन|नंबर)\b",
            text,
        )
    )
    if not wants_rich_profile:
        public = lookup(req, result, district)
        if public:
            public.setdefault("mode", "deterministic_demo")
            return public

    # Priority 3: Exact structured facility/price navigation
    facilities = repo.get_facilities()
    price_question = re.search(r"price|cost|fee|charge|kitn|kharch|दाम|शुल्क|खर्च|कीमत|कितन", text)
    if price_question and not knee:
        named = [
            f for f in facilities
            if (f.get("locality") and f["locality"].lower() in text)
            or f["hospital_name"].removeprefix("Demo ").split(" [")[0].lower() in text
        ]
        selected = [f for f in facilities if len(req.previous_hospitals) == 1 and f["hospital_id"] in req.previous_hospitals]
        targets = [f for f in (named or selected) if not district or f["district"] == district]
        if len(targets) == 1:
            service = result.get("resolved_service") or req.previous_service or "OPD"
            for pattern, key in [
                (r"cbc|सीबीसी", "CBC"),
                (r"mri|एमआरआई", "MRI"),
                (r"follow.?up", "FOLLOW_UP"),
                (r"opd|consultation|ओपीडी", "OPD"),
            ]:
                if re.search(pattern, text):
                    service = key
                    break
            return hospital_reply(
                dict(
                    action="navigate",
                    target_tab="hospitals",
                    mode="deterministic_demo",
                    resolved_district=targets[0]["district"],
                ),
                targets,
                repo,
                req,
                service,
            )
        if len(req.previous_hospitals) > 1 and re.search(r"this hospital|इस अस्पताल|is hospital", text):
            return dict(
                action="clarify",
                approved_text="अस्पताल चुनें।" if req.locale == "hi" else "Which hospital? Select its name or tell me its locality.",
                mode="deterministic_demo",
            )

    ids = [card.get("hospital_id") for card in result.get("evidence_cards", []) if card.get("type") == "facility"]
    if ids and not knee and not (req.previous_specialty == "Orthopaedics" and district and len(text.split()) <= 2) and result.get("target_tab") == "hospitals":
        providers = [f for hid in ids for f in facilities if f["hospital_id"] == hid]
        if providers:
            return hospital_reply(result, providers, repo, req)

    # Priority 4: Knee / Orthopaedic specialist navigation
    if knee or (req.previous_specialty == "Orthopaedics" and district and len(text.split()) <= 2):
        hi = req.locale == "hi"
        response: dict[str, Any] = dict(
            action="clarify",
            intent="specialty_navigation",
            locale=req.locale,
            resolved_specialty="Orthopaedics",
            resolved_district=district,
            mode="deterministic_demo",
            evidence_cards=[],
            alternatives=[],
        )
        response["context"] = dict(
            intent="specialty_navigation",
            specialty="Orthopaedics",
            district=district,
            hospitals=[],
            service=None,
            budget_cap_inr=None,
        )
        if not district:
            response["approved_text"] = (
                "किस जिले में हड्डी और जोड़ विशेषज्ञ खोजें?"
                if hi
                else "Which district should I search for an orthopaedic specialist?"
            )
            return response
        providers = [
            f for f in repo.get_facilities()
            if f["district"] == district and "Orthopaedics" in (f.get("specialties") or [])
        ]
        if not providers:
            response["approved_text"] = (
                f"{district} में हड्डी विशेषज्ञ की सूची उपलब्ध नहीं है।"
                if hi
                else f"No orthopaedics listing in our catalog for {district}."
            )
            return response
        response.update(action="navigate", target_tab="hospitals", mode="deterministic_demo")
        return hospital_reply(response, providers[:3], repo, req)

    # Priority 5: Grounded RAG enrichment for document/scheme/diagnostic/guideline/general queries
    # Never override short greetings/gibberish or PA vs AP clarification prompts
    is_clarify_service = result.get("action") == "clarify_service"
    is_short_ambiguous = result.get("action") == "clarify" and len(text.split()) < 2 and not re.search(
        r"\b(diabetes|hypertension|tuberculosis|dengue|malaria|asthma|pneumonia|cataract|appendicitis|hernia|gallstones|anemia|cbc|hba1c|lft|tsh|creatinine|ecg|mri|ayushman|pmjay|cardiology|neurology|orthopedics|nephrology)\b",
        text,
    )
    if not is_clarify_service and not is_short_ambiguous:
        is_price_or_cost = bool(re.search(r"\b(cost|price|fee|charge|rate|tariff|budget|cheap|cheaper|cheapest|kitna|kitne|kharch|kharcha|daam|shulk|सस्ता|खर्च|कीमत|शुल्क|कितन)\b", text))
        info_query = bool(
            re.search(
                r"\b(what is|what are|what does|why is|how|explain|symptom|symptoms|prevent|prevention|treatment|guideline|protocol|hba1c|liver|lft|cmp|bmp|cholesterol|thyroid|tsh|creatinine|vitamin|iron|platelet|hemogram|glucose|electrocardiogram|diabetes|hypertension|blood pressure|tuberculosis|dengue|malaria|asthma|pneumonia|kidney|cataract|appendicitis|hernia|gallstones|heart attack|stroke|anemia|prenatal|immunization|vaccine|maternal|empanelment|insurance|policy|financial assistance|patient rights|nhm|family planning|who|measure|meaning|doctor|doctors|timing|timings|schedule|hours|phone|contact|ab hospital|chirayu|peoples|noble|narmada|jk hospital|डॉक्टर|समय|टाइमिंग|क्यों|क्या होता|क्या होती|लक्षण|जानकारी)\b",
                text,
            )
            or any(not ch.isascii() for ch in req.query)
        )
        # Prefer grounded RAG excerpts for informational/medical/diagnostic/guideline questions (never hijack price queries)
        prefer_rag = (info_query and not is_price_or_cost) or (result.get("action") == "clarify" and len(text.split()) >= 3)
        return _attach_rag_and_llm(req, result, rag_retriever, prefer_rag_text=prefer_rag)

    return result


def hospital_reply(response: dict[str, Any], providers: list[dict[str, Any]], repo: Any, req: Any, service: str = "OPD") -> dict[str, Any]:
    hi = req.locale == "hi"
    prices = repo.get_prices()
    cards = []
    for facility in providers:
        hid = facility["hospital_id"]
        name = facility["hospital_name"].removesuffix(" [SYNTHETIC]")
        fees = []
        for row in prices:
            if (
                row.get("hospital_id") != hid
                or row.get("district") != facility["district"]
                or row.get("use_scope") != "provider_scenario"
            ):
                continue
            low = row.get("minimum_cost")
            high = row.get("maximum_cost")
            typical = row.get("typical_cost")
            if low is not None and high is not None:
                price = f"₹{low}–₹{high}" if low != high else f"₹{low}"
            elif typical is not None:
                price = f"₹{typical}"
            else:
                continue
            fees.append(dict(service=row["service_key"], price=price))
        matches = [fee["price"] for fee in fees if fee["service"] == service]
        display = ", ".join(dict.fromkeys(matches)) or ("शुल्क उपलब्ध नहीं" if hi else "Price unavailable")
        cards.append(
            dict(
                id=hid,
                name=name,
                address=(facility.get("address") or "").removesuffix(" [SYNTHETIC]"),
                specialties=facility.get("specialties") or [],
                fees=fees,
                price=f"{service} · {display}",
            )
        )
    ids = [card["id"] for card in cards]
    context = dict(response.get("context") or {})
    context.update(hospitals=ids[:5], district=providers[0]["district"], service=service)
    response.update(
        hospital_cards=cards,
        evidence_cards=[],
        resolved_hospitals=ids,
        context=context,
        approved_text="\n".join(f"{c['name']}, {c['price']}" for c in cards),
    )
    return response
