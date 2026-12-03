import os
import json
import asyncio
import datetime
import hashlib
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from sqlalchemy.orm import Session

from app.config import settings
from app.database import engine, Base, SessionLocal
from app.models import PoliticalParty, PoliticalProposal, InstitutionalBenchmark, AuditLog
from app.data.benchmark_data import BENCHMARKS_SEED
from app.data.seed_data import PARTIES_SEED, PROPOSALS_SEED
from app.data.historical_proposals import HISTORICAL_PROPOSALS_SEED
from app.ingestion.text_extractor import compute_content_hash
from app.ai.embeddings import get_text_embedding
from app.ai.ollama_client import ollama_client
from app.ai.deduplication_engine import is_duplicate_proposal
from app.ingestion.scheduler import start_scheduler, stop_scheduler

from app.api.parties import router as parties_router
from app.api.proposals import router as proposals_router
from app.api.comparison import router as comparison_router
from app.api.chat import router as chat_router
from app.api.ingestion import router as ingestion_router
from app.api.stats import router as stats_router
from app.api.audit import router as audit_router, seed_audit_history_if_empty
from app.api.admin import router as admin_router
from app.api.polls import router as polls_router

# Ensure all database tables including visitor_logs are created on startup
Base.metadata.create_all(bind=engine)


def seed_database_if_empty():
    """Seeds initial parties, documented proposals, and economic benchmarks if not present."""
    from sqlalchemy import text
    # NOTE: Base.metadata.create_all() is already called at module level (line above); no need to repeat here.
    try:
        with engine.connect() as conn:
            for tbl, col, ctype in [
                ("political_parties", "dossier_ai", "TEXT"),
                ("political_parties", "poll_percentage", "FLOAT"),
                ("political_parties", "previous_poll_percentage", "FLOAT"),
                ("political_parties", "last_poll_date", "DATETIME"),
                ("political_parties", "poll_trend", "VARCHAR(20)"),
                ("political_parties", "poll_sources", "VARCHAR(255)"),
                ("political_parties", "truthfulness_score", "FLOAT"),
                ("political_parties", "financial_reliability_score", "FLOAT"),
                ("political_proposals", "truth_score", "FLOAT"),
                ("political_proposals", "programmatic_statement", "TEXT"),
                ("political_proposals", "economic_feasibility_score", "FLOAT"),
                ("political_proposals", "economic_feasibility_verdict", "VARCHAR(80)"),
                ("political_proposals", "economic_analysis_json", "TEXT"),
                ("political_proposals", "veracity_analysis_json", "TEXT"),
                ("political_proposals", "evidence_sources_json", "TEXT"),
            ]:
                try:
                    conn.execute(text(f"ALTER TABLE {tbl} ADD COLUMN {col} {ctype}"))
                    conn.commit()
                except Exception:
                    pass
    except Exception:
        pass
    db: Session = SessionLocal()
    try:
        # Seed or sync parties
        existing_parties = {p.code: p for p in db.query(PoliticalParty).all()}
        for p_data in PARTIES_SEED:
            code = p_data["code"]
            if code not in existing_parties:
                print(f"[Database] Adding new party: {p_data['name']}")
                new_party = PoliticalParty(**p_data)
                db.add(new_party)
            else:
                curr = existing_parties[code]
                curr.name = p_data.get("name", curr.name)
                curr.coalition = p_data.get("coalition", curr.coalition)
                curr.leader = p_data.get("leader", curr.leader)
                curr.color = p_data.get("color", curr.color)
                curr.description = p_data.get("description", curr.description)
                curr.official_website = p_data.get("official_website", curr.official_website)
                # Sync certified poll benchmarks and official institutional scores
                from app.ingestion.poll_tracker import SURVEY_INSTITUTES_OBSERVATIONS
                bench = SURVEY_INSTITUTES_OBSERVATIONS.get(code)
                if not bench and code == "NOI_MOD":
                    bench = SURVEY_INSTITUTES_OBSERVATIONS.get("NM")
                elif not bench and code == "NM":
                    bench = SURVEY_INSTITUTES_OBSERVATIONS.get("NOI_MOD")

                # Only seed or update poll data if the party doesn't have a valid active percentage yet
                if not curr.poll_percentage or curr.poll_percentage == 0:
                    if bench:
                        s_vals = list(bench["surveys"].values())
                        curr.poll_percentage = round(sum(s_vals) / len(s_vals), 1)
                        curr.poll_sources = f"Media calcolata dall'AI su {len(s_vals)} istituti ({', '.join(list(bench['surveys'].keys())[:4])})"
                        prev_w = bench.get("previous_wave", curr.poll_percentage)
                        curr.previous_poll_percentage = prev_w
                        d = round(curr.poll_percentage - prev_w, 1)
                        curr.poll_trend = f"+{d:.1f}%" if d > 0 else (f"{d:.1f}%" if d < 0 else "stabile")
                    elif p_data.get("poll_percentage") is not None:
                        curr.poll_percentage = p_data["poll_percentage"]
                
                # Only set initial scores if party doesn't have them yet (prevents resetting dynamically computed scores)
                if (not curr.truthfulness_score or curr.truthfulness_score == 0) and p_data.get("truthfulness_score") is not None:
                    curr.truthfulness_score = p_data["truthfulness_score"]
                if (not curr.financial_reliability_score or curr.financial_reliability_score == 0) and p_data.get("financial_reliability_score") is not None:
                    curr.financial_reliability_score = p_data["financial_reliability_score"]
                if not curr.dossier_ai and p_data.get("dossier_ai"):
                    curr.dossier_ai = p_data["dossier_ai"]
        db.commit()

        # Seed / Sync Benchmarks incrementally by indicatore (adds any newly introduced benchmarks)
        existing_bench_names = {b.indicatore for b in db.query(InstitutionalBenchmark).all()}
        added_bench = 0
        for b_data in BENCHMARKS_SEED:
            if b_data["indicatore"] not in existing_bench_names:
                db.add(InstitutionalBenchmark(**b_data))
                existing_bench_names.add(b_data["indicatore"])
                added_bench += 1
        if added_bench > 0:
            db.commit()
            print(f"[Database] Seeded {added_bench} new institutional benchmarks (total {len(existing_bench_names)}).")

        # Non-destructive Proposal Persistence with Intelligent Deduplication
        parties_map = {p.name: p.id for p in db.query(PoliticalParty).all()}
        from app.ai.embeddings import _local_deterministic_embedding
        from app.ai.extractor import normalize_macro_topic
        from difflib import SequenceMatcher

        def _parse_ts_year(ts_obj) -> int:
            if isinstance(ts_obj, datetime.datetime):
                return ts_obj.year
            if isinstance(ts_obj, str) and len(ts_obj) >= 4 and ts_obj[:4].isdigit():
                return int(ts_obj[:4])
            return datetime.datetime.now(datetime.timezone.utc).year

        def _is_historical_evolution_pair(ts_a, ts_b, text_a: str, text_b: str) -> bool:
            yr_a, yr_b = _parse_ts_year(ts_a), _parse_ts_year(ts_b)
            if abs(yr_a - yr_b) >= 1:
                ratio = SequenceMatcher(None, (text_a or "").lower(), (text_b or "").lower()).ratio()
                if ratio < 0.85:
                    return True
            return False

        # Deduplicate all seed proposals before inserting (strict substantive matching, preserving multi-year evolution)
        deduped_seeds = []
        for raw_prop in (PROPOSALS_SEED + HISTORICAL_PROPOSALS_SEED):
            prop = dict(raw_prop)
            prop["macro_argomento"] = normalize_macro_topic(
                prop.get("macro_argomento", "Istituzioni"),
                prop.get("dichiarazione_sintesi", "")
            )
            is_dup = False
            for existing_idx, existing_seed in enumerate(deduped_seeds):
                if _is_historical_evolution_pair(
                    prop.get("timestamp"), existing_seed.get("timestamp"),
                    prop["dichiarazione_sintesi"], existing_seed["dichiarazione_sintesi"]
                ):
                    continue
                dup_matched, reason = is_duplicate_proposal(
                    party_a=prop["partito"],
                    topic_a=prop["macro_argomento"],
                    text_a=prop["dichiarazione_sintesi"],
                    party_b=existing_seed["partito"],
                    topic_b=existing_seed["macro_argomento"],
                    text_b=existing_seed["dichiarazione_sintesi"]
                )
                if dup_matched:
                    is_dup = True
                    # If current prop is more detailed or formal, replace the existing one
                    if len(prop["dichiarazione_sintesi"]) > len(existing_seed["dichiarazione_sintesi"]):
                        deduped_seeds[existing_idx] = prop
                    break
            if not is_dup:
                deduped_seeds.append(prop)

        # Normalize existing DB topics before checking against seeds
        existing_proposals = db.query(PoliticalProposal).all()
        topic_fixed = False
        for ep in existing_proposals:
            canon_t = normalize_macro_topic(ep.macro_argomento, ep.dichiarazione_sintesi)
            if canon_t != ep.macro_argomento:
                ep.macro_argomento = canon_t
                topic_fixed = True
        if topic_fixed:
            db.commit()

        existing_signatures = {
            (p.partito.strip(), p.macro_argomento.strip(), p.dichiarazione_sintesi.strip().lower()[:35])
            for p in existing_proposals
        }
        existing_hashes = {p.content_hash for p in existing_proposals if p.content_hash}
        existing_by_party = {}
        for p in existing_proposals:
            existing_by_party.setdefault(p.partito.strip().lower(), []).append(p)

        added_count = 0
        for prop in deduped_seeds:
            sig = (prop["partito"].strip(), prop["macro_argomento"].strip(), prop["dichiarazione_sintesi"].strip().lower()[:35])
            hash_key = compute_content_hash(f"{prop['partito']}_{prop['macro_argomento']}_{prop['dichiarazione_sintesi']}")

            if sig in existing_signatures or hash_key in existing_hashes:
                continue

            # Also check semantic/lexical duplicate against existing DB proposals for the same party
            already_covered = False
            for ep in existing_by_party.get(prop["partito"].strip().lower(), []):
                if _is_historical_evolution_pair(
                    prop.get("timestamp"), ep.timestamp,
                    prop["dichiarazione_sintesi"], ep.dichiarazione_sintesi
                ):
                    continue
                dup_matched, _ = is_duplicate_proposal(
                    party_a=prop["partito"],
                    topic_a=prop["macro_argomento"],
                    text_a=prop["dichiarazione_sintesi"],
                    party_b=ep.partito,
                    topic_b=ep.macro_argomento,
                    text_b=ep.dichiarazione_sintesi
                )
                if dup_matched:
                    already_covered = True
                    break
            if already_covered:
                continue

            party_id = parties_map.get(prop["partito"])
            emb_list = _local_deterministic_embedding(f"{prop['partito']} {prop['macro_argomento']} {prop['dichiarazione_sintesi']}")

            ts_val = prop.get("timestamp")
            if isinstance(ts_val, str):
                try:
                    ts_val = datetime.datetime.fromisoformat(ts_val)
                except Exception:
                    ts_val = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
            elif not isinstance(ts_val, datetime.datetime):
                ts_val = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)

            record = PoliticalProposal(
                party_id=party_id,
                partito=prop["partito"],
                macro_argomento=prop["macro_argomento"],
                dichiarazione_sintesi=prop["dichiarazione_sintesi"],
                tipo_azione=prop.get("tipo_azione", "Dichiarazione programmatica"),
                costo_stimato=prop.get("costo_stimato", "Non quantificato"),
                coperture_dichiarate=prop.get("coperture_dichiarate", "Non specificate"),
                fattibilita_finanziaria=prop.get("fattibilita_finanziaria"),
                fact_check_status=prop.get("fact_check_status", "In attesa di copertura"),
                fact_check_motivazione=prop.get("fact_check_motivazione"),
                fact_check_fonte=prop.get("fact_check_fonte"),
                truth_score=prop.get("truth_score", 75.0),
                fonte_url=prop.get("fonte_url", ""),
                fonte_titolo=prop.get("fonte_titolo"),
                fonte_testata=prop.get("fonte_testata"),
                raw_text=prop.get("raw_text") or f"{prop['dichiarazione_sintesi']}. Posizione politica formalizzata da {prop['partito']} in materia di {prop['macro_argomento']}.",
                content_hash=hash_key,
                embedding=json.dumps(emb_list) if emb_list else None,
                timestamp=ts_val
            )
            db.add(record)
            existing_signatures.add(sig)
            existing_hashes.add(hash_key)
            existing_by_party.setdefault(prop["partito"].strip().lower(), []).append(record)
            added_count += 1

        if added_count > 0:
            db.commit()
            print(f"[Database] Successfully seeded {added_count} policy proposals.")

        # Post-Seed Database Deduplication Pass: Remove any duplicated proposals across all topics
        existing_db_props = db.query(PoliticalProposal).order_by(PoliticalProposal.id).all()
        by_grp = {}
        db_to_delete = []
        for p in existing_db_props:
            grp_key = p.partito.strip().lower()
            if grp_key not in by_grp:
                by_grp[grp_key] = [p]
            else:
                dup_found = False
                for prev_p in by_grp[grp_key]:
                    if _is_historical_evolution_pair(
                        p.timestamp, prev_p.timestamp,
                        p.dichiarazione_sintesi, prev_p.dichiarazione_sintesi
                    ):
                        continue
                    p_emb = json.loads(p.embedding) if p.embedding else None
                    prev_emb = json.loads(prev_p.embedding) if prev_p.embedding else None
                    dup_matched, reason = is_duplicate_proposal(
                        party_a=p.partito,
                        topic_a=p.macro_argomento,
                        text_a=p.dichiarazione_sintesi,
                        party_b=prev_p.partito,
                        topic_b=prev_p.macro_argomento,
                        text_b=prev_p.dichiarazione_sintesi,
                        emb_a=p_emb,
                        emb_b=prev_emb
                    )
                    if dup_matched:
                        dup_found = True
                        # Keep the longer, more descriptive one
                        if len(p.dichiarazione_sintesi) > len(prev_p.dichiarazione_sintesi):
                            db_to_delete.append(prev_p)
                            by_grp[grp_key].remove(prev_p)
                            by_grp[grp_key].append(p)
                        else:
                            db_to_delete.append(p)
                        break
                if not dup_found:
                    by_grp[grp_key].append(p)

        for dp in db_to_delete:
            try:
                del_log = AuditLog(
                    event_type="cancellazione",
                    entity_type="programma",
                    entity_id=str(dp.id),
                    entity_name=f"{dp.partito}: {dp.macro_argomento}",
                    old_value=dp.dichiarazione_sintesi[:90] + "...",
                    new_value=None,
                    agent_responsible="DeduplicationAgent",
                    details=f"Cancellazione proposta duplicata di {dp.partito} ({dp.macro_argomento}): '{dp.dichiarazione_sintesi[:90]}...'.",
                    timestamp=datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
                )
                db.add(del_log)
                db.delete(dp)
            except Exception:
                pass
        if db_to_delete:
            db.commit()
            print(f"[Database] Post-seed clean: deleted {len(db_to_delete)} duplicate proposals from database.")

        # Purge any incomplete, cut-off, or clickbait proposals
        from app.ai.proposal_validator import sanitize_and_validate_proposal_statement
        all_current = db.query(PoliticalProposal).all()
        purged = []
        for p in all_current:
            # 1. Correct inverted coalition positions
            if p.partito == "Movimento 5 Stelle" and "attuazione del regionalismo differenziato" in p.dichiarazione_sintesi.lower():
                old_val = p.dichiarazione_sintesi
                p.dichiarazione_sintesi = "Referendum abrogativo e opposizione all'Autonomia Differenziata Calderoli a difesa dei servizi essenziali e dell'unità nazionale"
                p.tipo_azione = "Opposizione"
                p.fact_check_status = "Verificato"
                p.fact_check_motivazione = "M5S ha promosso e depositato oltre 500.000 firme per il referendum abrogativo totale della legge Calderoli sull'autonomia differenziata."
                mod_log = AuditLog(
                    event_type="modifica",
                    entity_type="programma",
                    entity_id=str(p.id),
                    entity_name=f"{p.partito}: {p.macro_argomento}",
                    old_value=old_val[:90] + "...",
                    new_value=p.dichiarazione_sintesi[:90] + "...",
                    agent_responsible="PolicyMergerAgent",
                    details=f"Rettifica e allineamento politico d'opposizione: '{p.dichiarazione_sintesi}'.",
                    timestamp=datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
                )
                db.add(mod_log)
                continue

            # 2. Correct vague slogan for M5S LSU/LPU
            if "restituire diritti a chi ha garantito per anni" in p.dichiarazione_sintesi.lower():
                old_val = p.dichiarazione_sintesi
                p.macro_argomento = "Lavoro"
                p.dichiarazione_sintesi = "Disegno di legge per il pieno riconoscimento previdenziale e la pensione equa dei lavoratori socialmente utili (LSU e LPU)"
                p.tipo_azione = "Proposta di legge"
                p.costo_stimato = "Circa 280 milioni € annui"
                p.coperture_dichiarate = "Fondo per le politiche attive del lavoro e riordino della spesa assistenziale INPS"
                p.fact_check_status = "Verificato"
                p.fact_check_motivazione = "DDL depositato dal gruppo M5S in Parlamento per sanare la disparità previdenziale dei lavoratori LSU e LPU."
                mod_log = AuditLog(
                    event_type="modifica",
                    entity_type="programma",
                    entity_id=str(p.id),
                    entity_name=f"{p.partito}: {p.macro_argomento}",
                    old_value=old_val[:90] + "...",
                    new_value=p.dichiarazione_sintesi[:90] + "...",
                    agent_responsible="PolicyMergerAgent",
                    details=f"Riformulazione da slogan astratto a disegno di legge parlamentare concreto: '{p.dichiarazione_sintesi}'.",
                    timestamp=datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
                )
                db.add(mod_log)
                continue

            val = sanitize_and_validate_proposal_statement(p.dichiarazione_sintesi)
            if not val:
                del_log = AuditLog(
                    event_type="cancellazione",
                    entity_type="programma",
                    entity_id=str(p.id),
                    entity_name=f"{p.partito}: {p.macro_argomento}",
                    old_value=p.dichiarazione_sintesi[:90] + "...",
                    new_value=None,
                    agent_responsible="DataSanitizerAgent",
                    details=f"Cancellazione proposta incompleta o non valida di {p.partito} ({p.macro_argomento}): '{p.dichiarazione_sintesi}'.",
                    timestamp=datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
                )
                db.add(del_log)
                db.delete(p)
                purged.append(p)
            elif val != p.dichiarazione_sintesi:
                p.dichiarazione_sintesi = val
        if purged:
            db.commit()
            print(f"[Database] Purged {len(purged)} incomplete/invalid proposals.")

        # Correct political inversions and purge press headlines
        gov_parties = {"Fratelli d'Italia", "Lega - Salvini Premier", "Forza Italia", "Noi Moderati", "Futuro Nazionale"}
        for p in db.query(PoliticalProposal).all():
            p_text = p.dichiarazione_sintesi.lower()
            if p.partito in gov_parties:
                if any(k in p_text for k in ["cannabis", "fine vita assistito", "eutanasia"]) and "contrariet" not in p_text:
                    p.dichiarazione_sintesi = "Contrarietà a qualsiasi legalizzazione delle droghe leggere, potenziamento delle comunità di recupero e tutela della vita dal concepimento alla morte naturale"
                    p.tipo_azione = "Dichiarazione programmatica"
                    p.fact_check_status = "Verificato"
                    p.fact_check_motivazione = f"Posizione ufficiale e programma politico di {p.partito} a contrasto delle dipendenze e tutela della vita."
            if "i programmi dei principali partiti su tasse" in p_text or "forbes" in p_text:
                db.delete(p)
            if p.partito == "Potere al Popolo" and p.macro_argomento == "Lavoro" and "9 euro" in p_text:
                p.dichiarazione_sintesi = "Salario minimo legale a 10 euro lordi l'ora indicizzato all'inflazione reale con ripristino della scala mobile"
            if p.partito == "Forza Italia" and p.macro_argomento == "Istituzioni" and "legittima difesa" in p_text:
                p.dichiarazione_sintesi = "Tutela del garantismo penale, riforma della carcerazione preventiva e abolizione del reato di abuso d'ufficio"
            if p.partito == "Fratelli d'Italia" and p.macro_argomento == "Diritti Civili" and "separazione delle carriere" in p_text:
                p.dichiarazione_sintesi = "Tutela della famiglia e della natalità con quoziente familiare, potenziamento degli asili nido e contrasto alla maternità surrogata"
        db.commit()

        # Strict deduplication for any remaining duplicate identical entries
        # FIX BUG-03: optimized from O(N²) queries to a single query + in-memory grouping O(N)
        from difflib import SequenceMatcher
        _dedup_all = db.query(PoliticalProposal).order_by(PoliticalProposal.id).all()
        _dedup_groups: dict = {}
        for _dp in _dedup_all:
            _dkey = (_dp.partito, _dp.macro_argomento)
            _dedup_groups.setdefault(_dkey, []).append(_dp)
        _ids_to_delete: set = set()
        for _dkey, _dgroup in _dedup_groups.items():
            for _di, _dp in enumerate(_dgroup):
                if _dp.id in _ids_to_delete:
                    continue
                for _dother in _dgroup[:_di]:
                    if _dother.id in _ids_to_delete:
                        continue
                    _ratio = SequenceMatcher(None, _dp.dichiarazione_sintesi.lower(), _dother.dichiarazione_sintesi.lower()).ratio()
                    _p_w = set(_dp.dichiarazione_sintesi.lower().split())
                    _o_w = set(_dother.dichiarazione_sintesi.lower().split())
                    if _ratio > 0.75 and len(_p_w & _o_w) >= 4:
                        _ids_to_delete.add(_dp.id)
                        break
        for _dp in _dedup_all:
            if _dp.id in _ids_to_delete:
                try:
                    db.delete(_dp)
                except Exception:
                    pass
        db.commit()

        # Deduplicate nuclear template clones across parties
        nuclear_clones = db.query(PoliticalProposal).filter(
            PoliticalProposal.macro_argomento == "Energia"
        ).all()
        for p in nuclear_clones:
            if "reintegro dell'energia nucleare pulita di nuova generazione" in p.dichiarazione_sintesi.lower():
                other = db.query(PoliticalProposal).filter(
                    PoliticalProposal.partito == p.partito,
                    PoliticalProposal.macro_argomento == "Energia",
                    PoliticalProposal.id != p.id
                ).first()
                if other:
                    db.delete(p)
                elif p.partito == "Azione":
                    p.dichiarazione_sintesi = "Piano Nazionale per il Nucleare con la realizzazione di 8 reattori modulari SMR entro il 2040 per assicurare energia a basso costo all'industria manifatturiera"
                elif p.partito == "Radicali Italiani":
                    p.dichiarazione_sintesi = "Abolizione immediata di tutti i sussidi ambientalmente dannosi (SAD), introduzione di una carbon tax neutra e riavvio dell'energia nucleare pulita"
                elif p.partito == "Partito Liberal Democratico":
                    p.dichiarazione_sintesi = "Quadro normativo e regolatorio per investimenti privati nel nucleare civile SMR e snellimento delle autorizzazioni per parchi rinnovabili"
        db.commit()

        # Ensure ORA! has clean authentic Sanità proposal
        ora_sanita = db.query(PoliticalProposal).filter(
            PoliticalProposal.partito == "ORA!",
            PoliticalProposal.macro_argomento == "Sanità"
        ).first()
        if not ora_sanita:
            ora_party = db.query(PoliticalParty).filter(PoliticalParty.name == "ORA!").first()
            p_id = ora_party.id if ora_party else None
            ora_sintesi = "Sanità di prossimità con convenzioni trasparenti e voucher universali per l'abbattimento immediato delle liste d'attesa"
            ora_hash = compute_content_hash(f"ORA!_Sanità_{ora_sintesi}")
            ora_emb = _local_deterministic_embedding(f"ORA! Sanità {ora_sintesi}")
            new_ora = PoliticalProposal(
                party_id=p_id,
                partito="ORA!",
                macro_argomento="Sanità",
                dichiarazione_sintesi=ora_sintesi,
                tipo_azione="Proposta di legge",
                costo_stimato="Invarianza di spesa a parità di budget SSN (riallocazione verso voucher concorrenziali)",
                coperture_dichiarate="Riorganizzazione delle convenzioni regionali e fondi ordinari SSN",
                fattibilita_finanziaria="Compatibile con i saldi di bilancio sanitario a parità di spesa pro-capite.",
                fact_check_status="Parzialmente verificato",
                fact_check_motivazione="Proposta programmatica di ORA! per l'efficientamento del servizio sanitario e la riduzione dei tempi d'attesa.",
                fact_check_fonte="Programma Politico ORA! - Sezione Sanità e Servizi",
                truth_score=80.0,
                fonte_url="https://movimento-ora.it",
                fonte_titolo="Programma Sanità e Liste d'Attesa",
                fonte_testata="ORA! Ufficio Studi",
                content_hash=ora_hash,
                embedding=json.dumps(ora_emb) if ora_emb else None,
                timestamp=datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
            )
            db.add(new_ora)
            db.commit()

        # Synchronize 'aggiunta' audit logs for all active valid proposals
        from app.api.audit import sync_audit_with_proposals
        sync_audit_with_proposals(db)

        # Autonomous AI Quality Auditor: Purge any non-compliant proposals, slogans, or event titles
        from app.ai.proposal_validator import purge_and_audit_invalid_proposals
        purge_res = purge_and_audit_invalid_proposals(db)
        if purge_res["deleted_count"] > 0 or purge_res["cleaned_count"] > 0:
            print(f"[Quality Gatekeeper] Auto-purge: {purge_res['deleted_count']} rimosse, {purge_res['cleaned_count']} ripulite.")

        print(f"[Database] All proposals are up to date and deduplicated ({db.query(PoliticalProposal).count()} total).")


        # Realistic Public Finance Audit: Art. 81 Cost. & Legge 196/2009
        try:
            from app.ai.fiscal_calculator import sanitize_proposal_title
            all_db_props = db.query(PoliticalProposal).all()
            
            FORMAL_ACT_KEYWORDS = [
                "legge", "decreto", "ddl", "a.c.", "a.s.", "atto di governo", 
                "delibera", "l.", "d.l.", "d.lgs.", "l. 86/2024", "l. 159/2024", "l. 14/2024"
            ]

            from app.ai.fact_checker import analyze_feasibility_and_factcheck, calculate_proposal_truthfulness_score
            from app.ai.fiscal_calculator import calculate_fiscal_impact_and_coverage, calculate_financial_coverage_percentage

            for p in all_db_props:
                canon_t = normalize_macro_topic(p.macro_argomento, p.dichiarazione_sintesi)
                if canon_t != p.macro_argomento:
                    p.macro_argomento = canon_t

                clean_t = sanitize_proposal_title(p.dichiarazione_sintesi, p.partito)
                if "le intese sul programma" in p.dichiarazione_sintesi.lower():
                    clean_t = "Riforma IRPEF ad aliquota marginale al 35%, taglio delle micro-tasse e azzeramento dei sussidi ambientalmente dannosi"
                    p.fonte_testata = "+Europa Ufficio Studi"
                if clean_t and clean_t != p.dichiarazione_sintesi:
                    p.dichiarazione_sintesi = clean_t

                # FIX AI-06: skip redundant re-calculation on startup if proposal already has valid fiscal & fact-check data
                needs_fiscal = not p.costo_stimato or p.costo_stimato.lower() in ["non quantificato", "non quantificata", "da definire"] or not p.coperture_dichiarate or len(p.coperture_dichiarate) < 15
                st_low = (p.fact_check_status or "").lower()
                score_contradiction = (
                    p.truth_score is None
                    or ("inattuabile" in st_low and p.truth_score > 40.0)
                    or ("fake" in st_low and p.truth_score > 20.0)
                    or ("esagerat" in st_low and p.truth_score > 65.0)
                    or (st_low == "verificato" and p.truth_score < 85.0)
                )
                needs_factcheck = not p.fact_check_status or not p.fact_check_motivazione or score_contradiction

                if needs_fiscal:
                    f_calc = calculate_fiscal_impact_and_coverage(
                        partito=p.partito,
                        macro_argomento=p.macro_argomento,
                        sintesi=p.dichiarazione_sintesi,
                        costo_stimato=p.costo_stimato,
                        coperture_dichiarate=p.coperture_dichiarate
                    )
                    p.costo_stimato = f_calc["costo_stimato"]
                    p.coperture_dichiarate = f_calc["coperture_dichiarate"]
                    p.fattibilita_finanziaria = f_calc["fattibilita_finanziaria"]

                if needs_factcheck or needs_fiscal:
                    feas_data = analyze_feasibility_and_factcheck(
                        partito=p.partito,
                        macro_argomento=p.macro_argomento,
                        sintesi=p.dichiarazione_sintesi,
                        costo_stimato=p.costo_stimato,
                        coperture=p.coperture_dichiarate,
                        raw_text=p.raw_text or "",
                        tipo_azione=p.tipo_azione or ""
                    )
                    feas, st, mot, src = feas_data[:4]
                    t_vote = feas_data[4] if len(feas_data) > 4 else calculate_proposal_truthfulness_score(st)
                    p.fact_check_status = st
                    p.fact_check_motivazione = mot
                    p.fact_check_fonte = src
                    p.truth_score = t_vote
            db.commit()

            # Dual Verification v2 & Programmatic Declaration Backfill (only runs for rows not yet enriched)
            from app.ai.verification_engine import run_dual_verification_deterministic
            from app.ai.programmatic_reformulator import build_programmatic_declaration_deterministic

            backfilled_v2 = 0
            for p in db.query(PoliticalProposal).all():
                if not p.economic_analysis_json or not p.veracity_analysis_json or not p.programmatic_statement:
                    dual = run_dual_verification_deterministic(
                        partito=p.partito,
                        macro_argomento=p.macro_argomento,
                        sintesi=p.dichiarazione_sintesi,
                        costo_stimato=p.costo_stimato,
                        coperture_dichiarate=p.coperture_dichiarate,
                        raw_text=p.raw_text or "",
                        tipo_azione=p.tipo_azione or "",
                    )
                    prog = build_programmatic_declaration_deterministic(
                        partito=p.partito,
                        macro_argomento=p.macro_argomento,
                        sintesi=p.dichiarazione_sintesi,
                        tipo_azione=p.tipo_azione or "Dichiarazione programmatica",
                        raw_text=p.raw_text or "",
                        fonte_testata=p.fonte_testata,
                        fonte_titolo=p.fonte_titolo,
                    )
                    econ = dual["economic_analysis"]
                    ver = dual["veracity_analysis"]
                    if not p.programmatic_statement:
                        p.programmatic_statement = json.dumps(prog, ensure_ascii=False)
                    if not p.economic_analysis_json:
                        p.economic_analysis_json = json.dumps(econ, ensure_ascii=False)
                        p.economic_feasibility_score = econ["fattibilita_economica_score"]
                        p.economic_feasibility_verdict = econ["verdetto_fattibilita"]
                    if not p.veracity_analysis_json:
                        p.veracity_analysis_json = json.dumps(ver, ensure_ascii=False)
                    if not p.evidence_sources_json and p.fonte_url:
                        p.evidence_sources_json = json.dumps([{
                            "title": p.fonte_titolo or p.dichiarazione_sintesi[:90],
                            "source": p.fonte_testata or "Archivio Parlamentare",
                            "url": p.fonte_url,
                            "date": p.timestamp.strftime("%Y-%m-%d") if p.timestamp else "",
                        }], ensure_ascii=False)
                    backfilled_v2 += 1
            if backfilled_v2 > 0:
                db.commit()
                print(f"[Database] Dual Verification v2 & Programmatic Declarations backfilled for {backfilled_v2} proposals.")

            # Recalculate and persist calibrated party truthfulness and coverage scores (exact party match)
            for party in db.query(PoliticalParty).all():
                p_props = db.query(PoliticalProposal).filter(
                    (PoliticalProposal.party_id == party.id) | (PoliticalProposal.partito == party.name)
                ).all()
                if p_props:
                    party.truthfulness_score = round(sum(calculate_proposal_truthfulness_score(pr.fact_check_status, pr.truth_score) for pr in p_props) / len(p_props), 1)
                    party.financial_reliability_score = round(sum(calculate_financial_coverage_percentage(pr.costo_stimato, pr.coperture_dichiarate, pr.dichiarazione_sintesi) for pr in p_props) / len(p_props), 1)
            db.commit()
            print("[Database] Realistic Art. 81 public finance audit and factual veracity applied cleanly.")
        except Exception as fe:
            print(f"[Database] Fiscal audit notice: {fe}")


        # Update all party dossiers on startup
        try:
            from app.ingestion.dossier_generator import update_all_party_dossiers
            update_all_party_dossiers(db)
        except Exception as de:
            print(f"[Database] Dossier update notice: {de}")

        # Seed initial audit history
        try:
            seed_audit_history_if_empty(db)
        except Exception as ae:
            print(f"[Database] Audit seed notice: {ae}")

    except Exception as e:
        db.rollback()
        print(f"[Database] Seeding error: {e}")
    finally:
        db.close()

async def _autonomous_self_keepalive():
    """
    Autonomous Keepalive: pings the public Render URL every 7 minutes.
    Because Render monitors incoming HTTP traffic on politilens.onrender.com, this public request
    resets Render's 15-minute idle timer, preventing the free tier container from sleeping.
    """
    await asyncio.sleep(45)  # Let server complete initial startup
    external_url = os.environ.get("RENDER_EXTERNAL_URL", "https://politclens.onrender.com")
    health_endpoint = f"{external_url.rstrip('/')}/api/health"
    print(f"[Keepalive] Autonomous 24/7 background keepalive loop started (target: {health_endpoint}).")
    
    while True:
        try:
            import urllib.request
            req = urllib.request.Request(
                health_endpoint,
                headers={"User-Agent": "PoliticLens-Autonomous-Keepalive/2.0 (+https://politclens.onrender.com)"}
            )
            # Run in thread pool to avoid blocking async event loop
            loop = asyncio.get_running_loop()
            def do_ping():
                with urllib.request.urlopen(req, timeout=15) as resp:
                    return resp.getcode()
            status = await loop.run_in_executor(None, do_ping)
            print(f"[Keepalive] Public ping status: {status} -> Render 15-min idle timer reset.")
        except Exception as e:
            print(f"[Keepalive] Public ping notice (will retry in 7 min): {e}")
        # Ping every 7 minutes (420 seconds) - safely below Render's 15-minute (900 seconds) timeout
        await asyncio.sleep(420)

@asynccontextmanager
async def lifespan(app: FastAPI):
    print("[PoliticLens] Inizializzazione piattaforma e database...")
    # FIX BUG-02: run seed in a background thread to avoid blocking the async event loop
    # seed_database_if_empty() is a long-running sync function (~5-60s) — asyncio.to_thread
    # lets FastAPI stay responsive to health checks during startup.
    await asyncio.to_thread(seed_database_if_empty)
    start_scheduler()
    
    # Autonomous startup poll sync (in background after 2 seconds)
    async def _startup_poll_sync():
        await asyncio.sleep(2)
        try:
            db_sync = SessionLocal()
            from app.ingestion.poll_tracker import run_poll_tracker_pipeline
            print("[PoliticLens] Sincronizzazione demoscopica iniziale all'avvio...")
            run_poll_tracker_pipeline(db_sync)
            db_sync.close()
        except Exception as e:
            print(f"[PoliticLens] Notice sincronizzazione demoscopica avvio: {e}")

    # Autonomous initial web ingestion pass (in background after 5 seconds)
    async def _startup_pipeline_scan():
        await asyncio.sleep(5)
        try:
            from app.ingestion.scheduler import run_pipeline_scan
            print("[PoliticLens] Esecuzione prima scansione web automatica...")
            await run_pipeline_scan()
        except Exception as e:
            print(f"[PoliticLens] Notice scansione web avvio: {e}")

    asyncio.create_task(_startup_poll_sync())
    asyncio.create_task(_startup_pipeline_scan())
    keepalive_task = asyncio.create_task(_autonomous_self_keepalive())
    yield
    print("[PoliticLens] Arresto servizi...")
    keepalive_task.cancel()
    stop_scheduler()

app = FastAPI(
    title="PoliticLens Backend API",
    description="Analizzatore e Comparatore Politico Autonomo, neutrale e 100% open-source.",
    version=settings.APP_VERSION,
    lifespan=lifespan
)

# CORS Middleware
# FIX SEC-01: allow_origins=["*"] combined with allow_credentials=True is forbidden by the CORS spec.
# Use explicit origins; set CORS_ORIGINS env var in production to match your frontend domain(s).
import os as _os
_CORS_ORIGINS = [
    o.strip() for o in _os.getenv(
        "CORS_ORIGINS",
        "http://localhost:3000,http://localhost:3001,https://politilens.onrender.com,https://politclens.onrender.com"
    ).split(",") if o.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(GZipMiddleware, minimum_size=1000)

# Helper to classify User-Agent for analytics
def parse_visitor_user_agent(ua_str: str) -> dict:
    if not ua_str:
        return {"device_type": "Desktop", "browser": "Altro", "os": "Sconosciuto"}
    ua_low = ua_str.lower()
    
    if "mobile" in ua_low or "android" in ua_low or "iphone" in ua_low:
        device_type = "Smartphone"
    elif "ipad" in ua_low or "tablet" in ua_low:
        device_type = "Tablet"
    elif "bot" in ua_low or "spider" in ua_low or "crawler" in ua_low or "render" in ua_low:
        device_type = "Bot / Crawler"
    else:
        device_type = "Desktop"
        
    if "edg" in ua_low:
        browser = "Microsoft Edge"
    elif "chrome" in ua_low and "chromium" not in ua_low:
        browser = "Google Chrome"
    elif "firefox" in ua_low:
        browser = "Mozilla Firefox"
    elif "safari" in ua_low and "chrome" not in ua_low:
        browser = "Apple Safari"
    elif "opera" in ua_low or "opr" in ua_low:
        browser = "Opera"
    else:
        browser = "Altro"
        
    if "windows" in ua_low:
        os_name = "Windows"
    elif "iphone" in ua_low or "ipad" in ua_low or "ios" in ua_low:
        os_name = "iOS"
    elif "android" in ua_low:
        os_name = "Android"
    elif "macintosh" in ua_low or "mac os" in ua_low:
        os_name = "macOS"
    elif "linux" in ua_low:
        os_name = "Linux"
    else:
        os_name = "Sconosciuto"
        
    return {"device_type": device_type, "browser": browser, "os": os_name}

IGNORED_STATIC_EXTENSIONS = (
    ".js", ".css", ".png", ".jpg", ".jpeg", ".gif", ".svg",
    ".ico", ".woff", ".woff2", ".ttf", ".map", ".json", ".txt"
)

# Visitor & Real-Time Telemetry Tracking Middleware
@app.middleware("http")
async def visitor_tracking_middleware(request: Request, call_next):
    response = await call_next(request)
    # Standard security headers
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    
    path = request.url.path
    if (
        path.startswith("/_next") or
        path.startswith("/api/admin") or
        path.startswith("/admin") or
        path == "/api/health" or
        path.endswith(IGNORED_STATIC_EXTENSIONS)
    ):
        return response

    try:
        from app.api.admin import extract_client_ip
        from app.database import SessionLocal
        from app.models import VisitorLog
        import datetime

        client_ip = extract_client_ip(request)
        # FIX SEC-04: anonymize IP for GDPR compliance — store only first 3 octets (IPv4) or hashed prefix (IPv6)
        if client_ip and "." in client_ip:
            ip_parts = client_ip.split(".")
            anon_ip = ".".join(ip_parts[:3]) + ".0"  # e.g. 192.168.1.0
        elif client_ip:
            anon_ip = hashlib.sha256(client_ip.encode()).hexdigest()[:16]  # IPv6 hash prefix
        else:
            anon_ip = "0.0.0.0"
        ua_str = request.headers.get("user-agent", "")
        method = request.method
        country = request.headers.get("cf-ipcountry")

        def _log_visit():
            db = SessionLocal()
            try:
                ua_info = parse_visitor_user_agent(ua_str)
                log = VisitorLog(
                    ip_address=anon_ip,
                    path=path,
                    method=method,
                    user_agent=ua_str[:500] if ua_str else None,
                    device_type=ua_info["device_type"],
                    browser=ua_info["browser"],
                    os_name=ua_info["os"],
                    country=country,
                    timestamp=datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
                )
                db.add(log)
                db.commit()
            except Exception:
                db.rollback()
            finally:
                db.close()

        asyncio.create_task(asyncio.to_thread(_log_visit))
    except Exception:
        pass

    return response

# Include API Routers
app.include_router(parties_router)
app.include_router(proposals_router)
app.include_router(comparison_router)
app.include_router(chat_router)
app.include_router(ingestion_router)
app.include_router(stats_router)
app.include_router(audit_router)
app.include_router(admin_router)
app.include_router(polls_router)


@app.get("/api/health")
async def health_check():
    from app.ai.llm_provider import llm_provider
    ollama_ok = await ollama_client.is_available()
    models = await ollama_client.list_models() if ollama_ok else []
    provider_info = await llm_provider.get_active_provider_info()
    return {
        "status": "online",
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "neutrality_policy": "Absolute Political Impartiality & Institutional Fact-Checking",
        "active_ai_provider": provider_info.get("provider", "deterministic"),
        "active_ai_label": provider_info.get("label", "PoliticLens Institutional AI Engine"),
        "ollama_connected": ollama_ok,
        "ollama_models": models
    }

# Unified Frontend Serving
# Find static files directory
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "..", "static")

if os.path.exists(STATIC_DIR):
    # Mount _next assets
    next_dir = os.path.join(STATIC_DIR, "_next")
    if os.path.exists(next_dir):
        app.mount("/_next", StaticFiles(directory=next_dir), name="next_assets")

    @app.get("/icon.svg")
    async def serve_icon():
        return FileResponse(os.path.join(STATIC_DIR, "icon.svg"))

    @app.get("/manifest.json")
    async def serve_manifest():
        return FileResponse(os.path.join(STATIC_DIR, "manifest.json"))

    @app.get("/favicon.ico")
    async def serve_favicon():
        return FileResponse(os.path.join(STATIC_DIR, "favicon.ico"))

    @app.get("/compare")
    async def serve_compare():
        return FileResponse(os.path.join(STATIC_DIR, "compare.html"))

    @app.get("/chat")
    async def serve_chat():
        return FileResponse(os.path.join(STATIC_DIR, "chat.html"))

    @app.get("/fact-check")
    async def serve_factcheck():
        return FileResponse(os.path.join(STATIC_DIR, "fact-check.html"))

    @app.get("/parties")
    async def serve_parties():
        return FileResponse(os.path.join(STATIC_DIR, "parties.html"))

    @app.get("/sources")
    async def serve_sources():
        return FileResponse(os.path.join(STATIC_DIR, "sources.html"))

    @app.get("/audit")
    async def serve_audit():
        return FileResponse(os.path.join(STATIC_DIR, "audit.html"))

    @app.get("/admin/visitors")
    async def serve_admin_visitors():
        admin_file = os.path.join(STATIC_DIR, "admin", "visitors.html")
        if os.path.exists(admin_file):
            return FileResponse(admin_file)
        return FileResponse(os.path.join(STATIC_DIR, "index.html"))

    @app.get("/admin")
    async def serve_admin():
        return RedirectResponse(url="/admin/visitors")

    @app.get("/")

    async def serve_root():
        index_file = os.path.join(STATIC_DIR, "index.html")
        if os.path.exists(index_file):
            return FileResponse(index_file)
        return await health_check()

    @app.get("/{full_path:path}")
    async def serve_catch_all(full_path: str):
        if full_path.startswith("api/"):
            return JSONResponse(status_code=404, content={"detail": "Not Found"})
        static_real = os.path.realpath(STATIC_DIR)
        file_path = os.path.realpath(os.path.join(STATIC_DIR, full_path))
        if file_path.startswith(static_real) and os.path.isfile(file_path):
            return FileResponse(file_path)
        html_file = os.path.realpath(os.path.join(STATIC_DIR, f"{full_path}.html"))
        if html_file.startswith(static_real) and os.path.isfile(html_file):
            return FileResponse(html_file)
        # Default fallback to index.html
        return FileResponse(os.path.join(STATIC_DIR, "index.html"))
else:
    @app.get("/")
    async def root():
        return await health_check()
