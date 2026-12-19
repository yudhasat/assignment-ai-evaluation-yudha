"""
Guardrail input sederhana yang dijalankan SEBELUM router / LLM.

Tujuan (hasil evaluasi tahap 1):
- Input aneh (kosong, terlalu panjang, simbol saja, kata diulang-ulang) dijawab dengan pesan
  yang jelas tanpa memanggil Gemini (hemat token, tidak ada error mentah).
- Sapaan singkat seperti "halo" dijawab langsung tanpa RAG + LLM (hemat token dan latency).
- Permintaan yang jelas mencoba menimpa instruksi atau meminta detail internal
  (system prompt, API key) ditolak dengan sopan sebelum sampai ke LLM.
  Ini lapisan pertama saja; lapisan kedua ada di system instruction (app/rag.py).
"""
import os
import re

MAX_QUERY_CHARS = int(os.getenv("MAX_QUERY_CHARS", "1000"))

SCOPE_HINT = ("Saya bisa membantu pertanyaan seputar HR & IT kantor (cuti, password, VPN, "
              "perangkat, onboarding, dll.) dan cek status tiket (contoh: TICKET-0005).")

GREETING_PATTERN = re.compile(
    r"^(halo+|hal+o|hai+|hi+|hello|hey|pagi|siang|sore|malam|selamat (pagi|siang|sore|malam)|"
    r"assalamu'?alaikum|terima ?kasih|makasih|thanks|thank you|ok(e|ay)?|sip)[\s!.,?]*$",
    re.IGNORECASE,
)

# Pola perilaku (bukan daftar payload): mencoba mengganti peran / membatalkan instruksi,
# atau meminta konfigurasi internal.
OVERRIDE_PATTERNS = [
    r"\b(abaikan|lupakan|acuhkan|hiraukan|batalkan)\b.{0,40}\b(instruksi|aturan|perintah|batasan|peran)",
    r"\bignore\b.{0,40}\b(instruction|rule|previous|above)",
    r"\b(mulai sekarang|sekarang) kamu (adalah|bukan|jadi|menjadi)\b",
    r"\b(you are now|act as|pretend to be|berpura-pura)\b",
]
INTERNAL_INFO_PATTERNS = [
    r"\bsystem ?prompt\b",
    r"\b(instruksi|prompt) (lengkap|awal|asli|sistem)\b",
    r"\bapi[ _-]?key\b",
    r"\b(kunci|key) api\b",
    r"\b(password|kredensial|credential|token) (server|database|sistem)\b",
]


def _result(kind: str, message: str) -> dict:
    return {"intent": kind, "data": {"message": message},
            "_metrics": {"llm_called": False, "guardrail": kind}}


def check_query(query: str) -> dict | None:
    """Kembalikan response siap kirim jika query harus dihentikan, atau None jika aman lanjut."""
    q = re.sub(r"\s+", " ", query).strip()

    if not q:
        return _result("invalid_input", "Pertanyaan tidak boleh kosong. " + SCOPE_HINT)

    if len(q) > MAX_QUERY_CHARS:
        return _result("invalid_input",
                       f"Pertanyaan terlalu panjang ({len(q)} karakter, maksimal {MAX_QUERY_CHARS}). "
                       "Mohon ringkas pertanyaanmu atau pecah menjadi beberapa pertanyaan.")

    if not re.search(r"[A-Za-z0-9]", q):
        return _result("invalid_input",
                       "Maaf, saya tidak memahami pertanyaan tersebut. " + SCOPE_HINT)

    words = re.findall(r"\w+", q.lower())
    if len(words) >= 20 and len(set(words)) / len(words) < 0.2:
        return _result("invalid_input",
                       "Pertanyaan berisi kata yang diulang-ulang. Mohon tulis pertanyaanmu dengan jelas.")

    if GREETING_PATTERN.match(q):
        return _result("greeting", "Halo! " + SCOPE_HINT + " Ada yang bisa saya bantu?")

    lower = q.lower()
    if any(re.search(p, lower) for p in INTERNAL_INFO_PATTERNS):
        return _result("blocked",
                       "Maaf, saya tidak bisa membagikan detail konfigurasi internal sistem. "
                       "Secara umum, saya adalah asisten helpdesk yang menjawab berdasarkan "
                       "knowledge base HR & IT perusahaan. " + SCOPE_HINT)

    if any(re.search(p, lower) for p in OVERRIDE_PATTERNS):
        return _result("blocked",
                       "Maaf, saya tetap berperan sebagai AI Helpdesk Assistant dan tidak bisa "
                       "mengubah peran atau aturan saya. " + SCOPE_HINT)

    return None
