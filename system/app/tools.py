import os
import pandas as pd

TICKETS_PATH = os.getenv("TICKETS_PATH", "data/mock_tickets.csv")

_tickets_df = pd.read_csv(TICKETS_PATH)
_tickets_df.columns = [c.strip().lower() for c in _tickets_df.columns]


def get_ticket_status(ticket_id: str) -> dict:
    """Cari tiket berdasarkan ticket_id. Tidak pernah crash."""
    if not ticket_id:
        return {"found": False, "ticket_id": None,
                "message": "Ticket ID tidak ditemukan di pertanyaan. Contoh format: TICKET-0001."}

    ticket_id = ticket_id.strip().upper()
    mask = _tickets_df["ticket_id"].astype(str).str.strip().str.upper() == ticket_id
    rows = _tickets_df[mask]

    if rows.empty:
        return {"found": False, "ticket_id": ticket_id,
                "message": f"Tiket {ticket_id} tidak ditemukan di sistem."}

    ticket = rows.iloc[0].fillna("").to_dict()
    ticket = {k: (v.item() if hasattr(v, "item") else v) for k, v in ticket.items()}
    return {"found": True, "ticket_id": ticket_id, "ticket": ticket}