import time

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.router import route

app = FastAPI(title="AI Helpdesk Assistant", version="1.0.0")


class AskRequest(BaseModel):
    query: str = Field(..., min_length=1, examples=["Bagaimana cara reset password?"])


@app.get("/")
def health():
    return {"status": "ok", "message": "AI Helpdesk Assistant is running"}


@app.post("/ask")
def ask(request: AskRequest):
    start = time.perf_counter()
    query = request.query.strip()
    if not query:
        return JSONResponse(status_code=400, content={
            "status": "error", "intent": None, "data": {"message": "Query tidak boleh kosong."}})
    try:
        result = route(query)
        data = result["data"]
        # [EVALUASI] Pindahkan metrik internal ke field "metrics" + total waktu server.
        metrics = data.pop("_metrics", {}) if isinstance(data, dict) else {}
        metrics["server_latency_ms"] = round((time.perf_counter() - start) * 1000, 1)
        print(f"[METRICS] intent={result['intent']} {metrics}")
        return {"status": "success", "intent": result["intent"], "data": data, "metrics": metrics}
    except ValueError as e:
        return JSONResponse(status_code=400, content={
            "status": "error", "intent": "unknown", "data": {"message": str(e)}})
    except Exception as e:
        return JSONResponse(status_code=503, content={
            "status": "error", "intent": None,
            "data": {"message": "Layanan AI sedang tidak dapat merespons. Coba lagi nanti.",
                     "detail": str(e)}})
