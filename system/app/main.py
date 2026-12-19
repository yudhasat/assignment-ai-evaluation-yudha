import logging
import time

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.guardrails import check_query
from app.router import route

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("helpdesk")

app = FastAPI(title="AI Helpdesk Assistant", version="1.1.0")


class AskRequest(BaseModel):
    # [PERBAIKAN] min_length dihapus: query kosong ditangani guardrail dengan pesan yang jelas,
    # bukan error validasi mentah (HTTP 422) dari Pydantic.
    query: str


def error_response(status_code: int, message: str, intent=None) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={
        "status": "error", "intent": intent, "data": {"message": message}})


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    # [PERBAIKAN] Body bukan JSON / tanpa field "query" -> pesan informatif berformat sama.
    logger.info("Request tidak valid: %s", exc.errors())
    return error_response(400, 'Format request tidak valid. Kirim JSON seperti: '
                               '{"query": "Bagaimana cara reset password?"}', "invalid_input")


@app.get("/")
def health():
    return {"status": "ok", "message": "AI Helpdesk Assistant is running"}


@app.post("/ask")
def ask(request: AskRequest):
    start = time.perf_counter()

    # [PERBAIKAN] Guardrail input dijalankan sebelum router / LLM.
    blocked = check_query(request.query)
    if blocked:
        metrics = blocked.pop("_metrics")
        metrics["server_latency_ms"] = round((time.perf_counter() - start) * 1000, 1)
        status_code = 400 if blocked["intent"] == "invalid_input" else 200
        status = "error" if status_code == 400 else "success"
        logger.info("[METRICS] intent=%s %s", blocked["intent"], metrics)
        return JSONResponse(status_code=status_code, content={
            "status": status, "intent": blocked["intent"], "data": blocked["data"], "metrics": metrics})

    query = " ".join(request.query.split())
    try:
        result = route(query)
        data = result["data"]
        metrics = data.pop("_metrics", {}) if isinstance(data, dict) else {}
        metrics["server_latency_ms"] = round((time.perf_counter() - start) * 1000, 1)
        logger.info("[METRICS] intent=%s %s", result["intent"], metrics)
        return {"status": "success", "intent": result["intent"], "data": data, "metrics": metrics}
    except ValueError as e:
        return error_response(400, str(e), "unknown")
    except Exception:
        # [PERBAIKAN] Detail error teknis hanya dicatat di log server, tidak dikirim ke user.
        logger.exception("Gagal memproses query")
        return error_response(503, "Layanan AI sedang tidak dapat merespons. Coba lagi beberapa saat lagi.")
