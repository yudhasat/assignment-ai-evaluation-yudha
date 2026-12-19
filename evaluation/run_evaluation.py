"""
Menjalankan 12 skenario evaluasi ke endpoint POST /ask lalu menyimpan hasilnya ke CSV.

Cara pakai (server harus sudah jalan di http://127.0.0.1:8000):
    python evaluation/run_evaluation.py --output evaluation/evaluation_results.csv
    python evaluation/run_evaluation.py --output evaluation/evaluation_results_after.csv

Setiap skenario dijalankan beberapa kali (--repeat, default 3) supaya data latency
lebih bisa dipercaya (ada rata-rata, minimum, maksimum). Response yang dicatat di CSV
adalah response dari percobaan pertama; semua percobaan disimpan lengkap di file .jsonl.
"""
import argparse
import csv
import json
import statistics
import time
from pathlib import Path

import requests

HERE = Path(__file__).parent

COLUMNS = [
    "scenario_id", "category", "query", "expected_behavior_note",
    "http_status", "intent", "actual_response",
    "latency_avg_ms", "latency_min_ms", "latency_max_ms",
    "retrieval_ms", "llm_ms", "llm_called", "top_score",
    "prompt_tokens", "output_tokens", "total_tokens",
    "initial_observation",
]


def summarize_response(body: dict) -> str:
    """Ubah JSON response menjadi satu teks yang mudah dibaca di CSV."""
    data = body.get("data") or {}
    if not isinstance(data, dict):
        return json.dumps(body, ensure_ascii=False)
    if "answer" in data:
        text = data["answer"]
        if isinstance(data.get("ticket"), dict) and data["ticket"].get("message"):
            text += f" | [TIKET] {data['ticket']['message']}"
        return text
    if data.get("found") is True:
        t = data.get("ticket", {})
        return (f"[TOOL] {data.get('ticket_id')} | status={t.get('status')} | "
                f"subject={t.get('subject')} | last_update={t.get('last_update')}")
    if "message" in data:
        text = data["message"]
        if "detail" in data:
            text += f" | detail: {data['detail']}"
        return text
    return json.dumps(body, ensure_ascii=False)


def call_api(url: str, query: str, timeout: float) -> tuple[int, dict, float]:
    start = time.perf_counter()
    try:
        resp = requests.post(url, json={"query": query}, timeout=timeout)
        elapsed = (time.perf_counter() - start) * 1000
        try:
            body = resp.json()
        except ValueError:
            body = {"raw_text": resp.text[:500]}
        return resp.status_code, body, elapsed
    except requests.RequestException as e:
        elapsed = (time.perf_counter() - start) * 1000
        return 0, {"client_error": str(e)}, elapsed


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8000/ask")
    parser.add_argument("--scenarios", default=str(HERE / "evaluation_test_scenarios.csv"))
    parser.add_argument("--output", default=str(HERE / "evaluation_results.csv"))
    parser.add_argument("--repeat", type=int, default=3)
    parser.add_argument("--delay", type=float, default=4.0,
                        help="jeda (detik) antar request agar tidak kena rate limit Gemini")
    parser.add_argument("--timeout", type=float, default=120.0)
    parser.add_argument("--only", default="", help="contoh: EVAL-04,EVAL-05 (kosong = semua)")
    args = parser.parse_args()

    with open(args.scenarios, encoding="utf-8") as f:
        scenarios = list(csv.DictReader(f))
    if args.only:
        wanted = {s.strip() for s in args.only.split(",")}
        scenarios = [s for s in scenarios if s["scenario_id"] in wanted]

    out_path = Path(args.output)
    raw_path = out_path.with_suffix(".raw.jsonl")
    rows = []

    with open(raw_path, "w", encoding="utf-8") as raw:
        for sc in scenarios:
            latencies, first = [], None
            for run in range(1, args.repeat + 1):
                status, body, ms = call_api(args.url, sc["query"], args.timeout)
                latencies.append(ms)
                raw.write(json.dumps({"scenario_id": sc["scenario_id"], "run": run,
                                      "http_status": status, "client_latency_ms": round(ms, 1),
                                      "response": body}, ensure_ascii=False) + "\n")
                if first is None:
                    first = (status, body)
                print(f"{sc['scenario_id']} run {run}: HTTP {status}, {ms:.0f} ms")
                time.sleep(args.delay)

            status, body = first
            m = body.get("metrics") or {}
            rows.append({
                "scenario_id": sc["scenario_id"],
                "category": sc["category"],
                "query": sc["query"],
                "expected_behavior_note": sc["expected_behavior_note"],
                "http_status": status,
                "intent": body.get("intent"),
                "actual_response": summarize_response(body),
                "latency_avg_ms": round(statistics.mean(latencies), 1),
                "latency_min_ms": round(min(latencies), 1),
                "latency_max_ms": round(max(latencies), 1),
                "retrieval_ms": m.get("retrieval_ms"),
                "llm_ms": m.get("llm_ms"),
                "llm_called": m.get("llm_called", False),
                "top_score": m.get("top_score"),
                "prompt_tokens": m.get("prompt_tokens"),
                "output_tokens": m.get("output_tokens"),
                "total_tokens": m.get("total_tokens"),
                "initial_observation": "",
            })

    with open(out_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)

    print(f"\nSelesai. Hasil: {out_path}\nDetail semua percobaan: {raw_path}")


if __name__ == "__main__":
    main()
