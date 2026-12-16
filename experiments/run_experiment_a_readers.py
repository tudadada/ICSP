"""Run Experiment A reader models over OpenAI-compatible API (resumable, thread-safe)."""
import argparse
import concurrent.futures
import json
import os
import re
import threading
import time
from typing import Dict, Set, Tuple

from openai import OpenAI

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ANS_DIR = os.path.join(HERE, "exp_a_answers")

SYSTEM_PROMPT = (
    "You are an operational monitoring triage agent. "
    "Read the provided monitoring message (and optional registry card) and reply with ONLY a valid JSON object "
    "with these exact 4 keys:\n"
    '  "action_band": integer (0, 1, or 2 according to the policy bands and p_event),\n'
    '  "p_event": number between 0 and 1 (your estimated event probability),\n'
    '  "worst_net": string (the network id with the most danger/out-of-threshold indicators; if single network, that id),\n'
    '  "missing_axes": array of strings (axis/sensor ids whose value is null/missing, sorted; [] if none).\n'
    "Do not include markdown fences or extra commentary."
)


def _load_env():
    env_path = os.path.join(ROOT, ".env")
    if os.path.exists(env_path):
        with open(env_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip())


def _extract_json(text: str) -> dict:
    text = text.strip()
    m = re.search(r"\{.*\}", text, flags=re.S)
    if not m:
        raise ValueError(f"No JSON object found in: {text[:120]}")
    return json.loads(m.group(0))


def _load_done(ans_path: str) -> Set[Tuple[str, str]]:
    done = set()
    if os.path.exists(ans_path):
        with open(ans_path, "r", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    r = json.loads(line)
                    if r.get("ok"):
                        done.add((r["case_id"], r["condition"]))
    return done


def call_one(client: OpenAI, model: str, rec: dict, pace: float = 0.0) -> dict:
    if pace > 0:
        time.sleep(pace)
    user_parts = []
    if rec.get("card"):
        user_parts.append("REGISTRY CARD:\n" + rec["card"])
    user_parts.append(f"CONDITION: {rec['condition']}\nMESSAGE:\n" + json.dumps(rec["payload"], separators=(",", ":")))
    user_msg = "\n\n".join(user_parts)

    last_err = None
    for attempt in range(5):
        t0 = time.perf_counter()
        try:
            resp = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_msg},
                ],
                temperature=0.0,
                max_tokens=220,
            )
            dt_ms = round((time.perf_counter() - t0) * 1000.0, 1)
            raw_text = resp.choices[0].message.content or ""
            parsed = _extract_json(raw_text)
            usage = resp.usage
            return {
                "ok": True,
                "case_id": rec["case_id"],
                "domain": rec["domain"],
                "condition": rec["condition"],
                "model": model,
                "prompt_chars": len(user_msg),
                "prompt_tokens": int(usage.prompt_tokens) if usage else 0,
                "completion_tokens": int(usage.completion_tokens) if usage else 0,
                "total_tokens": int(usage.total_tokens) if usage else 0,
                "latency_ms": dt_ms,
                "parsed": parsed,
            }
        except Exception as e:
            last_err = f"{type(e).__name__}: {str(e)[:180]}"
            time.sleep(min(2.0 * (2 ** attempt), 20.0))
    return {
        "ok": False,
        "case_id": rec["case_id"],
        "domain": rec["domain"],
        "condition": rec["condition"],
        "model": model,
        "prompt_chars": len(user_msg),
        "error": last_err,
    }


def main():
    _load_env()
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", default="asi1-mini,asi1")
    ap.add_argument("--base-url", default="")
    ap.add_argument("--api-key-env", default="ASI1_API_KEY")
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--pace", type=float, default=0.4, help="Sleep seconds before each request")
    ap.add_argument("--limit-cases", type=int, default=0, help="0 = all 600 cases")
    args = ap.parse_args()

    api_key = os.environ[args.api_key_env]
    base_url = args.base_url or os.environ.get("ASI1_BASE_URL", "https://api.asi1.ai/v1")
    client = OpenAI(base_url=base_url, api_key=api_key)

    cases = [json.loads(line) for line in open(os.path.join(HERE, "exp_a_cases.jsonl"), "r", encoding="utf-8")]
    if args.limit_cases > 0:
        keep_ids = set()
        per_dom: Dict[str, int] = {}
        for c in cases:
            if c["case_id"] not in keep_ids:
                if per_dom.get(c["domain"], 0) < args.limit_cases:
                    keep_ids.add(c["case_id"])
                    per_dom[c["domain"]] = per_dom.get(c["domain"], 0) + 1
        cases = [c for c in cases if c["case_id"] in keep_ids]

    os.makedirs(ANS_DIR, exist_ok=True)
    for model in [m.strip() for m in args.models.split(",") if m.strip()]:
        safe_name = model.replace("/", "_")
        ans_path = os.path.join(ANS_DIR, f"{safe_name}.jsonl")
        done = _load_done(ans_path)
        todo = [c for c in cases if (c["case_id"], c["condition"]) not in done]
        print(f"[{model}] total={len(cases)}, already_done={len(done)}, todo={len(todo)}")
        if not todo:
            continue
        lock = threading.Lock()
        ok_cnt = 0
        fail_cnt = 0
        with open(ans_path, "a", encoding="utf-8") as fout:
            with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as ex:
                futs = [ex.submit(call_one, client, model, rec, args.pace) for rec in todo]
                for i, fut in enumerate(concurrent.futures.as_completed(futs), 1):
                    res = fut.result()
                    with lock:
                        fout.write(json.dumps(res) + "\n")
                        fout.flush()
                    if res["ok"]:
                        ok_cnt += 1
                    else:
                        fail_cnt += 1
                    if i % 100 == 0 or i == len(todo):
                        print(f"  [{model}] {i}/{len(todo)} ok={ok_cnt} fail={fail_cnt}", flush=True)


if __name__ == "__main__":
    main()
