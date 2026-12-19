import re

from app.tools import get_ticket_status
from app.rag import generate_answer

TICKET_ID_PATTERN = re.compile(r"\bTICKET[-\s]?(\d+)\b", re.IGNORECASE)
TICKET_KEYWORDS = ["status tiket", "tiket saya", "cek tiket", "ticket status", "my ticket",
                   "status ticket", "tiket yang saya"]
# [PERBAIKAN] Penanda bahwa query juga berisi pertanyaan informasi (bukan hanya cek tiket).
QUESTION_MARKERS = ["kenapa", "mengapa", "bagaimana", "gimana cara", "apa itu",
                    "apakah", "berapa", "why", "how to"]


def extract_ticket_id(query: str) -> str | None:
    match = TICKET_ID_PATTERN.search(query)
    if not match:
        return None
    return f"TICKET-{int(match.group(1)):04d}"


def detect_intent(query: str) -> str:
    q = query.lower()
    ticket_id = extract_ticket_id(query)
    if not ticket_id and not any(k in q for k in TICKET_KEYWORDS):
        return "faq"
    # [PERBAIKAN] Query campuran tanpa ticket ID (mis. "kenapa laptop lambat dan gimana cek
    # tiketnya") sebelumnya langsung masuk ticket_status sehingga bagian pertanyaannya hilang.
    if not ticket_id and any(m in q for m in QUESTION_MARKERS):
        return "faq_and_ticket"
    return "ticket_status"


def route(query: str) -> dict:
    intent = detect_intent(query)
    if intent == "ticket_status":
        return {"intent": intent, "data": get_ticket_status(extract_ticket_id(query))}
    if intent == "faq_and_ticket":
        data = generate_answer(query)
        data["ticket"] = get_ticket_status(None)  # minta klarifikasi ticket ID, bukan menebak
        return {"intent": intent, "data": data}
    if intent == "faq":
        return {"intent": intent, "data": generate_answer(query)}
    raise ValueError(f"Intent tidak dikenali: {intent}")
