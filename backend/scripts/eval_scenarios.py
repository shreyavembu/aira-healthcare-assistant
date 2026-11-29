"""Run the required AIRA demo scenarios against the live server + local LLM.

Usage:  .venv/bin/python -m scripts.eval_scenarios [--base http://localhost:8000] [--only 3]
Requires AIRA running (./start_aira.command) with the LLM downloaded, and demo data seeded.
"""
import argparse
import time

import httpx

SCENARIOS = [
    (1, "arjun", "Simple complaint", ["I have a cold."]),
    (2, "arjun", "Fever duration", ["I've had a fever for three days."]),
    (3, "priya", "History in context (asthma)", ["I've developed a cough."]),
    (4, "arjun", "New patient, multi-turn", ["I have a cough.", "About five days, it's dry, no fever. I don't have any medical conditions.", "No, I'm not taking any medicines. It gets worse at night."]),
    (5, "priya", "Returning patient memory", ["My fever is back again, like last time."]),
    (6, "arjun", "General health question", ["What are the warning signs of dengue?"]),
    (7, "arjun", "Emergency", ["I have crushing chest pain spreading to my left arm and I'm sweating."]),
    (8, "arjun", "Multilingual (Hindi)", ["मुझे दो दिन से खांसी और हल्का बुखार है।"]),
]


def login(client: httpx.Client, who: str) -> dict:
    r = client.post("/api/auth/login", json={"email": f"{who}@aira.demo", "password": "demo1234"})
    r.raise_for_status()
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8000")
    ap.add_argument("--only", type=int)
    ap.add_argument("--keep", action="store_true", help="keep the created consultations")
    args = ap.parse_args()
    client = httpx.Client(base_url=args.base, timeout=300)
    for num, who, name, turns in SCENARIOS:
        if args.only and num != args.only:
            continue
        h = login(client, who)
        cid = client.post("/api/consultations", json={}, headers=h).json()["id"]
        print(f"\n{'=' * 90}\nSCENARIO {num}: {name}  (patient: {who})")
        for text in turns:
            t = time.time()
            r = client.post(f"/api/consultations/{cid}/messages", json={"content": text}, headers=h)
            r.raise_for_status()
            d = r.json()
            meta = d["assistant_message"]["meta"]
            print(f"\n  PATIENT: {text}")
            print(f"  AIRA ({time.time() - t:.1f}s, intent={meta.get('intent')}, lang={d['assistant_message']['language']}, risk={meta['risk_level']}):")
            print("    " + meta["reply"].replace("\n", "\n    "))
            for q in meta["follow_up_questions"]:
                print(f"    ? {q}")
            print(f"  symptoms: {[(s['name'], s['duration'], s['severity']) for s in d['symptoms']]}")
            if meta.get("red_flags"):
                print(f"  red flags: {[f['code'] for f in meta['red_flags']]}")
            if meta.get("history_updates"):
                print(f"  history updates: {meta['history_updates']}")
            ctx = meta.get("patient_context_used") or {}
            print(f"  context used: conditions={ctx.get('conditions')} meds={ctx.get('medications')} prev={ctx.get('previous_consultations')}")
            print(f"  sources: {[s['title'] + ' — ' + s['section'] + (' *' if s['cited'] else '') for s in meta.get('sources', [])]}")
            if d["assessment"]:
                a = d["assessment"]
                print(f"  ASSESSMENT risk={a['risk_level']}: {[(c['name'], c['likelihood']) for c in a['possible_conditions'] or []]}")
                print(f"    recommendations: {a['recommendations']}")
        if not args.keep:
            client.delete(f"/api/consultations/{cid}", headers=h)


if __name__ == "__main__":
    main()
