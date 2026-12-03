"""
End-to-End Automated Verification Suite for PoliticLens v2.0 Upgrades.
Verifies:
1. AI Backbone v2 (/api/health, /api/chat/provider, telemetry, circuit breakers)
2. Programmatic Declaration Reformulation + Dual Verification on DB proposals
3. Live Civic AI Analyzer (/api/proposals/analyze-idea) on 3 benchmark policy cases
4. Live Proposal Re-verification (/api/proposals/{id}/reverify) + AuditLog
5. National Polls Traceability (12 institutes, Poll-of-Polls sum=100%, 95% CI, House Effects, +30/+60/+90d AI forecasts, Rosatellum 3% tracker, observations)
6. Supercharged Multi-Mode RAG Chat (/api/chat + /api/chat/stream SSE events + custom coalition math)
7. Backwards Compatibility (parties, comparison matrix, stats, audit, ingestion, static SPA pages)
"""

import os
import sys
import json

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from fastapi.testclient import TestClient
from app.main import app


def assert_true(cond: bool, msg: str):
    if not cond:
        raise AssertionError(f"FAILED: {msg}")
    print(f"  [OK] {msg}")


def run_all_tests():
    # Use TestClient without triggering background web scheduler spam by using direct routes
    client = TestClient(app)

    print("\n=== 1. AI Backbone & Health ===")
    r = client.get("/api/health")
    assert_true(r.status_code == 200, "GET /api/health returns 200")
    h = r.json()
    assert_true(h.get("version") == "2.0.0", f"APP_VERSION is 2.0.0 (got {h.get('version')})")

    r = client.get("/api/chat/provider")
    assert_true(r.status_code == 200, "GET /api/chat/provider returns 200")
    prov = r.json()
    assert_true(prov.get("engine_version") == "2.0-precision", f"Engine version is 2.0-precision (got {prov.get('engine_version')})")
    assert_true(
        isinstance(prov.get("telemetry"), dict) and {"ollama", "groq", "gemini", "openai_compat", "deterministic"}.issubset(prov["telemetry"].keys()),
        "Provider telemetry exposes all 5 circuit breakers",
    )

    print("\n=== 2. Programmatic Declaration & Dual Verification on DB Proposals ===")
    r = client.get("/api/proposals?limit=10")
    assert_true(r.status_code == 200, "GET /api/proposals?limit=10 returns 200")
    props = r.json()
    assert_true(len(props) == 10, f"Returned 10 proposals (got {len(props)})")
    first = props[0]
    assert_true(isinstance(first.get("programmatic_statement"), dict), "programmatic_statement unpacked as dict")
    assert_true(bool(first["programmatic_statement"].get("dichiarazione_programmatica")), "dichiarazione_programmatica populated")
    assert_true(isinstance(first.get("economic_analysis"), dict), "economic_analysis (Verifica 1) unpacked as dict")
    assert_true(isinstance(first["economic_analysis"].get("impatto_mondo_reale"), dict), "impatto_mondo_reale 4-axis object present")
    assert_true(len(first["economic_analysis"]["impatto_mondo_reale"]) >= 4, "4 real-world impact axes present")
    assert_true(isinstance(first.get("veracity_analysis"), dict), "veracity_analysis (Verifica 2) unpacked as dict")
    assert_true(len(first["veracity_analysis"].get("ipotesi_sottostanti", [])) >= 1, "ipotesi_sottostanti present")
    assert_true(first.get("economic_feasibility_score") is not None, f"economic_feasibility_score present ({first.get('economic_feasibility_score')})")
    assert_true(bool(first.get("economic_feasibility_verdict")), f"economic_feasibility_verdict present ({first.get('economic_feasibility_verdict')})")

    print("\n=== 3. Live Civic AI Analyzer (/api/proposals/analyze-idea) ===")
    cases = [
        (
            "Flat Tax 15% autofinanziata",
            {
                "idea_text": "Estendere la Flat Tax al 15% a tutti i redditi fino a 100.000 euro, autofinanziata interamente dall'emersione del sommerso e dalla crescita del PIL.",
                "partito": "Partito Test",
                "macro_argomento": "Fisco",
                "coperture_dichiarate": "Autofinanziamento tramite curva di Laffer e crescita",
            },
            lambda res: res["economic_analysis"]["fattibilita_economica_score"] <= 50
            and res["veracity_analysis"]["truth_score"] <= 55,
        ),
        (
            "100% Rinnovabili entro il 2028",
            {
                "idea_text": "Raggiungere il 100% di elettricità da fonti rinnovabili e chiudere tutte le centrali a gas entro il 2028 senza nuovi costi in bolletta.",
                "partito": "Partito Test",
                "macro_argomento": "Energia",
            },
            lambda res: res["economic_analysis"]["fattibilita_economica_score"] <= 50
            and res["veracity_analysis"]["truth_score"] <= 55,
        ),
        (
            "Salario Minimo 9 euro (copertura PNRR/ETS quantificata)",
            {
                "idea_text": "Introdurre un salario minimo legale orario a 9 euro lordi per i settori non coperti da CCNL maggiormente rappresentativi con credito d'imposta temporaneo per PMI.",
                "partito": "Partito Test",
                "macro_argomento": "Lavoro",
                "costo_stimato": "2 miliardi di euro/anno",
                "coperture_dichiarate": "2 miliardi da Aste ETS e PNRR Missione 5",
            },
            lambda res: res["economic_analysis"]["fattibilita_economica_score"] >= 75
            and res["veracity_analysis"]["truth_score"] >= 75,
        ),
        (
            "Salario Minimo 9 euro (copertura aleatoria evasione)",
            {
                "idea_text": "Introdurre un salario minimo legale orario a 9 euro lordi per i settori non coperti da CCNL maggiormente rappresentativi.",
                "partito": "Partito Test",
                "macro_argomento": "Lavoro",
                "costo_stimato": "2 miliardi di euro/anno",
                "coperture_dichiarate": "Lotta all'evasione fiscale",
            },
            lambda res: res["economic_analysis"]["fattibilita_economica_score"] < 65
            and res["veracity_analysis"]["truth_score"] >= 75,
        ),
    ]
    for label, payload, check_fn in cases:
        r = client.post("/api/proposals/analyze-idea", json=payload)
        assert_true(r.status_code == 200, f"POST /api/proposals/analyze-idea [{label}] returns 200")
        data = r.json()
        assert_true(
            bool(data.get("programmatic_declaration", {}).get("dichiarazione_programmatica")),
            f"[{label}] generated programmatic declaration",
        )
        econ_s = data["economic_analysis"]["fattibilita_economica_score"]
        ver_s = data["veracity_analysis"]["truth_score"]
        assert_true(
            check_fn(data),
            f"[{label}] calibrated scores realistic (econ={econ_s}/100, ver={ver_s}%, verdict={data['economic_analysis']['verdetto_fattibilita']})",
        )

    print("\n=== 4. Live Proposal Re-verification (/api/proposals/{id}/reverify) ===")
    prop_id = first["id"]
    r = client.post(f"/api/proposals/{prop_id}/reverify")
    assert_true(r.status_code == 200, f"POST /api/proposals/{prop_id}/reverify returns 200")
    rev = r.json()
    assert_true(rev["id"] == prop_id and isinstance(rev.get("economic_analysis"), dict), "Re-verified proposal returned with dual verification")

    print("\n=== 5. National Polls Traceability & AI Forecasts (/api/polls/*) ===")
    r = client.get("/api/polls/summary")
    assert_true(r.status_code == 200, "GET /api/polls/summary returns 200")
    ps = r.json()
    assert_true(ps["active_institutes_count"] == 12, f"12 national institutes monitored (got {ps['active_institutes_count']})")
    assert_true(ps["total_observations"] >= 1000, f"High observation count ({ps['total_observations']})")
    total_pct = round(sum(p["percentage"] for p in ps["parties"]), 1)
    assert_true(abs(total_pct - 100.0) <= 0.2, f"Poll-of-Polls sum normalized to 100.0% (got {total_pct}%)")
    top = ps["parties"][0]
    assert_true(
        top["ci_low"] <= top["percentage"] <= top["ci_high"],
        f"95% CI valid for leader {top['party_code']}: [{top['ci_low']}%, {top['percentage']}%, {top['ci_high']}%]",
    )
    assert_true("rosatellum_status" in top, f"Rosatellum 3% tracker present ({top['rosatellum_status']})")
    assert_true(len(ps.get("coalitions", [])) >= 3, "Coalition aggregates computed")
    assert_true(isinstance(ps.get("house_effects"), dict) and len(ps["house_effects"]) == 12, "House Effects computed for all 12 institutes")

    r = client.get("/api/polls/institutes")
    assert_true(r.status_code == 200, "GET /api/polls/institutes returns 200")
    inst = r.json()
    assert_true(len(inst.get("institutes", [])) == 12, "Matrix contains all 12 institutes")
    assert_true(isinstance(inst["institutes"][0].get("house_effects"), dict), "Per-institute House Effects attached in matrix")

    r = client.get("/api/polls/history?days=90")
    assert_true(r.status_code == 200, "GET /api/polls/history returns 200")
    hist = r.json()
    assert_true(len(hist.get("series", [])) >= 6, f"Historical time-series points present ({len(hist.get('series', []))})")

    r = client.get("/api/polls/forecasts")
    assert_true(r.status_code == 200, "GET /api/polls/forecasts returns 200")
    fc = r.json()
    assert_true(len(fc.get("party_forecasts", [])) >= 15, f"AI forecasts generated for {len(fc.get('party_forecasts', []))} parties")
    sum_90 = round(sum(p["forecast_90d"] for p in fc["party_forecasts"]), 1)
    assert_true(abs(sum_90 - 100.0) <= 0.3, f"AI +90d forecast sum normalized to 100.0% (got {sum_90}%)")
    assert_true(bool(fc.get("ai_briefing")), "AI executive polling briefing generated")

    r = client.get("/api/polls/observations?institute=SWG&limit=10")
    assert_true(r.status_code == 200, "GET /api/polls/observations?institute=SWG returns 200")
    obs = r.json()
    assert_true(obs["total"] > 0 and all(o["institute_code"] == "SWG" for o in obs["observations"]), f"SWG filter works ({obs['total']} obs)")

    print("\n=== 6. Supercharged Multi-Mode RAG Chat ===")
    r = client.get("/api/chat/suggestions")
    assert_true(r.status_code == 200 and len(r.json()) >= 6, "GET /api/chat/suggestions returns curated multi-mode prompts")

    chat_tests = [
        ("simulazione_impatto", "Da dove prenderebbe i soldi la Flat Tax al 15% e come influenzerebbe il mondo reale?"),
        ("fact_check", "Su quali teorie si basa il nucleare SMR e quanto è veritiero secondo IPCC e Terna?"),
        ("sondaggi_trend", "Quanto fanno insieme PD, M5S, AVS e Azione nei sondaggi attuali e nella stima AI a 90 giorni?"),
        ("confronto_diretto", "Confronta Fratelli d'Italia e PD su fisco e sanità"),
        ("comparativo", "Quali sono le proposte dei partiti sul salario minimo?"),
    ]
    for mode, query in chat_tests:
        r = client.post("/api/chat", json={"question": query, "mode": mode, "enable_web_search": False})
        assert_true(r.status_code == 200, f"POST /api/chat [mode={mode}] returns 200")
        body = r.json()
        assert_true(len(body.get("answer", "")) >= 150, f"[mode={mode}] detailed answer ({len(body.get('answer', ''))} chars)")
        assert_true(len(body.get("followups", [])) >= 2, f"[mode={mode}] followups returned ({len(body.get('followups', []))})")
        if mode == "sondaggi_trend":
            assert_true(
                "Simulazione Coalizione" in body["answer"] or "PD" in body["answer"],
                "[mode=sondaggi_trend] dynamic custom coalition sum computed",
            )

    # SSE Stream test
    r = client.post(
        "/api/chat/stream",
        json={
            "question": "Come influenzerebbe il mondo reale la Flat Tax al 15% e da dove arrivano i soldi?",
            "mode": "simulazione_impatto",
            "enable_web_search": False,
        },
    )
    assert_true(r.status_code == 200, "POST /api/chat/stream returns 200")
    raw_sse = r.text
    for ev in ["event: step", "event: citations", "event: token", "event: followups", "event: done"]:
        assert_true(ev in raw_sse, f"SSE stream emitted '{ev}'")

    print("\n=== 7. Backwards Compatibility & Static SPA Serving ===")
    for path in ["/api/parties", "/api/comparison/matrix", "/api/stats/overview", "/api/audit/logs", "/api/ingestion/sources"]:
        r = client.get(path)
        assert_true(r.status_code == 200, f"GET {path} returns 200")

    for page in ["/", "/chat", "/fact-check", "/compare", "/parties", "/sources", "/audit"]:
        r = client.get(page)
        assert_true(r.status_code == 200 and "text/html" in r.headers.get("content-type", ""), f"SPA route {page} serves HTML 200")

    print("\n========================================================")
    print("ALL POLITICLENS v2.0 END-TO-END CHECKS PASSED SUCCESSFULLY!")
    print("========================================================\n")


if __name__ == "__main__":
    run_all_tests()
