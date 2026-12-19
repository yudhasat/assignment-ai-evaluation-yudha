import re

from app.tools import get_ticket_status
from app.rag import generate_answer

TICKET_ID_PATTERN = re.compile(r"\bTICKET[-\s]?(\d+)\b", re.IGNORECASE)
TICKET_KEYWORDS = ["status tiket", "tiket saya", "cek tiket", "ticket status", "my ticket", "status ticket"]


def extract_ticket_id(query: str) -> str | None:
    match = TICKET_ID_PATTERN.search(query)
    if not match:
        return None
    return f"TICKET-{int(match.group(1)):04d}"


def detect_intent(query: str) -> str:
    q = query.lower()
    if extract_ticket_id(query) or any(k in q for k in TICKET_KEYWORDS):
        return "ticket_status"
    return "faq"


def route(query: str) -> dict:
    intent = detect_intent(query)
    if intent == "ticket_status":
        return {"intent": intent, "data": get_ticket_status(extract_ticket_id(query))}
    if intent == "faq":
        return {"intent": intent, "data": generate_answer(query)}
    raise ValueError(f"Intent tidak dikenali: {intent}")