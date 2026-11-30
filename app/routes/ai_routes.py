

# ============================================================================
# AI PERSONALIZED AGENDA BUILDER & .ICS CALENDAR EXPORT
# ============================================================================

class AgendaBuildRequest(BaseModel):
    interests: List[str]
    max_sessions: int = 5


def _parse_iso_dt(val: Any) -> Optional[datetime]:
    if isinstance(val, datetime):
        return val
    if isinstance(val, str) and val.strip():
        try:
            return datetime.fromisoformat(val.replace("Z", "+00:00"))
        except Exception:
            return None
    return None


@router.post("/agenda/build")
@limiter.limit("10/minute")
async def build_personalized_agenda(
    request: Request,
    payload: AgendaBuildRequest,
    db: Session = Depends(get_db),
    current_user: Any = Depends(get_current_user),
):
    """Build a conflict-free personalized event schedule from live sessions using Groq + deterministic overlap guard."""
    interests = [i.strip() for i in payload.interests if i.strip()]
    if not interests:
        raise HTTPException(status_code=400, detail="Select at least one interest")

    sessions = db.query(SessionModel).order_by(SessionModel.start_time.asc()).all()
    if not sessions:
        return {"status": "success", "agenda": [], "message": "No sessions available yet."}

    catalog = [
        {
            "id": s.id,
            "title": s.title,
            "category": getattr(s, "category", "General"),
            "speaker": getattr(s, "speaker_name", "Speaker"),
            "location": getattr(s, "location", "Main Hall"),
            "start_time": s.start_time.isoformat() if getattr(s, "start_time", None) else None,
            "end_time": s.end_time.isoformat() if getattr(s, "end_time", None) else None,
            "description": (getattr(s, "description", "") or "")[:160],
        }
        for s in sessions
    ]

    prompt = f"""You are an expert event concierge. Pick up to {payload.max_sessions} non-overlapping sessions from the catalog below that best match these attendee interests: {', '.join(interests)}.

Catalog:
{json.dumps(catalog)}

Return ONLY valid JSON with no markdown:
{{
  "picks": [
    {{"session_id": 1, "why": "One short sentence (max 14 words) explaining why this matches their interests."}}
  ]
}}"""

    reasons_by_id: dict[int, str] = {}
    ai_raw = _call_groq_with_fallback(
        messages=[{"role": "user", "content": prompt}],
        temperature=0.3,
        max_tokens=700,
    )
    if ai_raw:
        try:
            clean = ai_raw.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
            parsed = json.loads(clean)
            for item in parsed.get("picks", []):
                reasons_by_id[int(item["session_id"])] = str(item.get("why", "")).strip()
        except Exception as e:
            logger.warning(f"Agenda AI parse fallback used: {e}")

    keywords = [w.lower() for interest in interests for w in interest.split() if len(w) > 2]
    ranked = []
    for item in catalog:
        sid = item["id"]
        blob = f"{item['title']} {item['category']} {item['description']}".lower()
        kw_hits = sum(1 for kw in keywords if kw in blob)
        ai_bonus = 50 if sid in reasons_by_id else 0
        ranked.append((ai_bonus + kw_hits, item))

    ranked.sort(key=lambda x: x[0], reverse=True)

    chosen = []
    occupied: list[tuple[datetime, datetime]] = []
    for _, item in ranked:
        if len(chosen) >= payload.max_sessions:
            break
        start_dt = _parse_iso_dt(item["start_time"])
        end_dt = _parse_iso_dt(item["end_time"]) or (start_dt + timedelta(hours=1) if start_dt else None)
        if start_dt and end_dt:
            if any(start_dt < occ_end and end_dt > occ_start for occ_start, occ_end in occupied):
                continue
            occupied.append((start_dt, end_dt))
        chosen.append({
            **item,
            "why": reasons_by_id.get(item["id"]) or f"Matches your interest in {interests[0]}",
        })

    chosen.sort(key=lambda x: x["start_time"] or "")
    return {"status": "success", "interests": interests, "agenda": chosen}


@router.get("/agenda/export.ics", response_class=PlainTextResponse)
async def export_agenda_ics(
    session_ids: str = Query(..., description="Comma-separated session IDs, e.g. 1,3,5"),
    db: Session = Depends(get_db),
    current_user: Any = Depends(get_current_user),
):
    """Generate a standard .ics calendar file for Google/Apple/Outlook Calendar."""
    ids = [int(x) for x in session_ids.split(",") if x.strip().isdigit()]
    if not ids:
        raise HTTPException(status_code=400, detail="No valid session IDs provided")

    sessions = db.query(SessionModel).filter(SessionModel.id.in_(ids)).order_by(SessionModel.start_time.asc()).all()
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//EventAI//Smart Agenda//EN",
        "CALSCALE:GREGORIAN",
    ]
    now_stamp = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")

    for s in sessions:
        start_dt = _parse_iso_dt(getattr(s, "start_time", None)) or datetime.utcnow()
        end_dt = _parse_iso_dt(getattr(s, "end_time", None)) or (start_dt + timedelta(hours=1))
        summary = (s.title or "EventAI Session").replace("\n", " ")
        location = (getattr(s, "location", "Main Hall") or "Main Hall").replace("\n", " ")
        desc = (getattr(s, "description", "") or "").replace("\n", " ")[:250]

        lines.extend([
            "BEGIN:VEVENT",
            f"UID:eventai-session-{s.id}@eventai.app",
            f"DTSTAMP:{now_stamp}",
            f"DTSTART:{start_dt.strftime('%Y%m%dT%H%M%SZ')}",
            f"DTEND:{end_dt.strftime('%Y%m%dT%H%M%SZ')}",
            f"SUMMARY:{summary}",
            f"LOCATION:{location}",
            f"DESCRIPTION:{desc}",
            "END:VEVENT",
        ])

    lines.append("END:VCALENDAR")
    return PlainTextResponse(
        content="\r\n".join(lines),
        media_type="text/calendar",
        headers={"Content-Disposition": 'attachment; filename="eventai-agenda.ics"'},
    )
