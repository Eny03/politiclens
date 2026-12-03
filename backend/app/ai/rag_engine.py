"""
PoliticLens Precision RAG & Multi-Tool AI Chat Engine (v2.0).

Capabilities:
- 5 specialized AI operating modes:
  1. `comparativo`: Balanced multi-party comparison & programmatic manifesto synthesis
  2. `confronto_diretto`: Head-to-head symmetric party comparison
  3. `fact_check`: Epistemic & empirical veracity audit (assumptions, theories, ISTAT/IPCC/Constitution)
  4. `simulazione_impatto`: Economic coverage, funding sources & 4-axis real-world impact simulator
  5. `sondaggi_trend`: National 12-institute Poll-of-Polls, House Effects, AI 30/60/90d forecasts & dynamic coalition sums
- Hybrid BM25+ (Italian stemming + domain synonym graph) + 384d Dense Semantic Cosine + Reciprocal Rank Fusion (RRF)
- Live Dual Verification tool for arbitrary "what-if" policy simulations inside chat
- Optional Live Web Search augmentation (`enable_web_search=True`)
- Context-aware follow-up suggestions & rich SSE telemetry
"""

import json
import re
import time
import math
import datetime
import asyncio
from typing import List, Dict, Any, Optional, Tuple, AsyncGenerator
from sqlalchemy.orm import Session
from app.config import settings
from app.models import PoliticalProposal, PoliticalParty, InstitutionalBenchmark
from app.schemas import ChatQueryRequest, ChatQueryResponse, CitationItem
from app.ai.embeddings import (
    get_text_embedding,
    cosine_similarity,
    get_bm25_index,
    reciprocal_rank_fusion,
)
from app.ai.llm_provider import llm_provider
from app.ai.fact_checker import calculate_proposal_truthfulness_score
from app.ai.fiscal_calculator import calculate_financial_coverage_percentage
from app.ai.verification_engine import run_dual_verification_deterministic

ITALIAN_MONTHS = {
    1: "Gennaio", 2: "Febbraio", 3: "Marzo", 4: "Aprile",
    5: "Maggio", 6: "Giugno", 7: "Luglio", 8: "Agosto",
    9: "Settembre", 10: "Ottobre", 11: "Novembre", 12: "Dicembre",
}

MODE_INSTRUCTIONS = {
    "comparativo": (
        "MODALITÀ COMPARATIVA MULTI-PARTITO: Offri una panoramica bilanciata delle dichiarazioni programmatiche di "
        "maggioranza, opposizione e centro sul tema richiesto, mettendo a confronto obiettivi, coperture, impatto reale e veridicità."
    ),
    "confronto_diretto": (
        "MODALITÀ TESTA A TESTA: Confronta in modo rigorosamente simmetrico i due o più partiti richiesti "
        "su proposte programmatiche, costi stimati, da dove prendono i fondi, impatto reale, veridicità delle ipotesi e sondaggi."
    ),
    "fact_check": (
        "MODALITÀ VERIDICITÀ & FONDATEZZA TEORICA: Concentrati sulla veridicità empirica e teorica delle idee: "
        "scomponi le ipotesi sottostanti, verifica se le teorie economiche/scientifiche/giuridiche sono confermate o smentite da "
        "ISTAT, Eurostat, Banca d'Italia, INPS, IPCC, Terna e Corte Costituzionale."
    ),
    "simulazione_impatto": (
        "MODALITÀ COPERTURE & IMPATTO SUL MONDO REALE: Analizza in profondità da dove arriverebbero i soldi "
        "(classificazione Art. 81 Cost. / UPB, % PIL e % Manovra), simula gli effetti concreti sui 4 assi del mondo reale "
        "(Conti Pubblici & Mercati, Famiglie & Lavoro, Imprese & Economia, Servizi/Ambiente/UE) ed esprimi un giudizio chiaro "
        "se la proposta sia realisticamente fattibile o meno."
    ),
    "sondaggi_trend": (
        "MODALITÀ SONDAGGI NAZIONALI & STIME AI: Analizza l'osservatorio nazionale Poll-of-Polls su 12 istituti certificati "
        "(SWG, YouTrend, Ipsos, Demopolis, Euromedia, Tecnè, BiDiMedia, Ixè, Noto, EMG, Piepoli, Lab21), includendo IC 95%, "
        "House Effects, variazioni 7g/30g, proiezioni AI Damped Holt a 30/60/90 giorni, soglia Rosatellum 3% e somme coalizioni."
    ),
}


def _build_rag_system_prompt(mode: Optional[str] = "comparativo") -> str:
    now = datetime.datetime.now(datetime.timezone.utc)
    today = f"{now.day} {ITALIAN_MONTHS.get(now.month, str(now.month))} {now.year}"
    mode_key = (mode or "comparativo").strip().lower()
    mode_hint = MODE_INSTRUCTIONS.get(mode_key, MODE_INSTRUCTIONS["comparativo"])
    return f"""Sei PoliticLens AI v2, la piattaforma di intelligence politica, econometria pubblica e fact-checking scientifico per l'Italia.
Data corrente: {today}. XIX Legislatura in corso (2022-2027).
Rispondi con tono istituzionale, rigoroso, neutrale, chiaro ed enciclopedico.
{mode_hint}
Regole inderogabili:
1. Neutralità algoritmica assoluta: tratta maggioranza, opposizione e centro con pari dignità analitica.
2. Doppia Verifica Separata: distingui SEMPRE chiaramente tra (A) Coperture economiche, provenienza fondi, impatto sul mondo reale e fattibilità realistica, e (B) Veridicità delle idee / fondatezza empirico-teorica delle ipotesi sottostanti.
3. Precisione numerica e fedeltà alle fonti: usa esclusivamente i numeri reali presenti nel contesto (archivio proposte, dual verification, sondaggi 12 istituti, proiezioni AI, benchmark MEF/ISTAT/UPB ed eventuali notizie web verificate). Non inventare dati.
4. Struttura ad alta leggibilità: usa Markdown pulito (titoli ###/####, tabelle comparative, callout > [!NOTE], elenchi chiari con cifre in backtick).
5. Coerenza multi-turno: gestisci con precisione domande di follow-up riferite alla conversazione precedente."""


_embedding_cache: Dict[int, Tuple[int, List[float]]] = {}


def _get_embedding_cached(prop: PoliticalProposal) -> List[float]:
    raw = prop.embedding or ""
    raw_sig = hash(raw)
    cached = _embedding_cache.get(prop.id)
    if cached and cached[0] == raw_sig:
        return cached[1]
    if raw:
        try:
            vec = json.loads(raw)
            _embedding_cache[prop.id] = (raw_sig, vec)
            return vec
        except Exception:
            pass
    _embedding_cache[prop.id] = (raw_sig, [])
    return []


def _safe_json(raw: Optional[str]) -> Optional[Dict[str, Any]]:
    if not raw:
        return None
    if isinstance(raw, dict):
        return raw
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        return None


PARTY_KEYWORDS = {
    "Fratelli d'Italia": ["fratelli d'italia", "fdi", "giorgia meloni", "meloni"],
    "Partito Democratico": ["partito democratico", "pd", "elly schlein", "schlein"],
    "Movimento 5 Stelle": ["movimento 5 stelle", "m5s", "giuseppe conte", "conte", "cinquestelle"],
    "Lega - Salvini Premier": ["lega - salvini premier", "lega", "salvini", "matteo salvini"],
    "Forza Italia": ["forza italia", "fi", "tajani", "antonio tajani", "berlusconi"],
    "Alleanza Verdi e Sinistra": ["alleanza verdi e sinistra", "avs", "bonelli", "fratoianni", "verdi e sinistra"],
    "Azione": ["azione", "calenda", "carlo calenda"],
    "Italia Viva": ["italia viva", "iv", "renzi", "matteo renzi"],
    "+Europa": ["+europa", "più europa", "piu europa", "magi", "riccardo magi", "bonino", "emma bonino"],
    "Partito Liberal Democratico": ["partito liberal democratico", "pld", "libdem", "marattin", "luigi marattin"],
    "Noi Moderati": ["noi moderati", "maurizio lupi", "lupi"],
    "Futuro Nazionale": ["futuro nazionale", "fnv", "futnaz", "vannacci", "roberto vannacci"],
    "ORA!": ["movimento ora", "partito ora", "forchielli", "alberto forchielli", "boldrin", "michele boldrin", "drin drin", "ora!"],
    "Democrazia Sovrana Popolare": ["democrazia sovrana popolare", "dsp", "rizzo", "marco rizzo"],
    "Rifondazione Comunista": ["rifondazione comunista", "prc", "acerbo", "maurizio acerbo"],
    "Potere al Popolo": ["potere al popolo", "pap", "collot", "marta collot", "granato"],
    "Radicali Italiani": ["radicali italiani", "radicali", "hallissey", "matteo hallissey", "crivellini"],
    "Südtiroler Volkspartei": ["südtiroler volkspartei", "sudtiroler volkspartei", "svp", "steger", "dieter steger"],
    "Sud chiama Nord": ["sud chiama nord", "scn", "cateno de luca", "de luca cateno", "laura castelli"],
    "Pace Terra Dignità": ["pace terra dignità", "pace terra dignita", "ptd", "michele santoro", "santoro"],
    "Partito Socialista Italiano": ["partito socialista italiano", "partito socialista", "psi", "enzo maraio", "maraio"],
    "Alternativa Popolare": ["alternativa popolare", "bandecchi", "stefano bandecchi", "paolo alli"],
}

PARTY_NAME_TO_CODE = {
    "Fratelli d'Italia": "FDI", "Partito Democratico": "PD", "Movimento 5 Stelle": "M5S",
    "Lega - Salvini Premier": "LEGA", "Forza Italia": "FI", "Alleanza Verdi e Sinistra": "AVS",
    "Azione": "AZ", "Italia Viva": "IV", "+Europa": "PIUEU", "Partito Liberal Democratico": "LIBDEM",
    "Noi Moderati": "NM", "Futuro Nazionale": "FUTNAZ", "ORA!": "ORA",
    "Democrazia Sovrana Popolare": "DSP", "Rifondazione Comunista": "PRC", "Potere al Popolo": "PAP",
    "Radicali Italiani": "RAD", "Südtiroler Volkspartei": "SVP", "Sud chiama Nord": "SCN",
    "Pace Terra Dignità": "PTD", "Partito Socialista Italiano": "PSI", "Alternativa Popolare": "AP",
}

TOPIC_KEYWORDS = {
    "Fisco": ["fisco", "tasse", "flat tax", "irpef", "patrimoniale", "extraprofitti", "rottamazione", "concordato", "evasione", "aliquote", "cuneo fiscale", "accise", "superbonus", "liberalizzazioni", "tassazione"],
    "Lavoro": ["salario minimo", "salario", "lavoro", "stipendi", "occupazione", "retribuzioni", "precariato", "settimana corta", "contrattazione", "reddito di cittadinanza", "rdc", "scala mobile", "lsu", "lpu"],
    "Pensioni": ["pensione", "pensioni", "pensioni minime", "quota 41", "quota 103", "fornero", "uscita a 64", "opzione donna", "previdenza", "ape sociale", "tfr"],
    "Sanità": ["sanità", "sanita", "ssn", "medici", "ospedali", "liste d'attesa", "liste attesa", "fondo sanitario", "infermieri", "cup", "pronto soccorso", "mes sanitario"],
    "Energia": ["nucleare", "smr", "rinnovabili", "eolico", "fotovoltaico", "energia", "bollette", "trivelle", "gas", "decarbonizzazione", "comunità energetiche", "ambiente", "clima", "sad"],
    "Istruzione": ["scuola", "docenti", "insegnanti", "istruzione", "università", "universita", "its", "tempo pieno", "fuga di cervelli", "asili nido", "ricerca"],
    "Istituzioni": ["premierato", "autonomia differenziata", "lep", "riforma costituzionale", "bicameralismo", "giustizia", "separazione delle carriere", "csm", "legittima difesa", "upb"],
    "Diritti Civili": ["cittadinanza", "ius scholae", "ius soli", "cannabis", "fine vita", "eutanasia", "matrimonio egualitario", "ddl zan", "gpa", "diritti civili", "carceri", "maternità surrogata"],
    "Immigrazione": ["immigrazione", "migranti", "sbarchi", "albania", "cpr", "blocco navale", "confini", "decreto flussi", "accoglienza", "bossi-fini", "rimpatri"],
    "Politica Estera": ["ucraina", "armi", "russia", "spese militari", "nato", "difesa", "piano mattei", "europa", "ue", "medio oriente", "israele", "palestina", "eurobond", "esteri", "politica estera"],
    "Infrastrutture": ["ponte sullo stretto", "ponte di messina", "infrastrutture", "tav", "treni", "ferrovie", "rete idrica", "dissesto idrogeologico", "brennero", "trasporti", "piano casa"],
}


def detect_entities_and_topics(query: str) -> Tuple[List[str], List[str]]:
    q_low = (query or "").lower()
    matched_parties: List[str] = []
    for party, keys in PARTY_KEYWORDS.items():
        for k in keys:
            pattern = r"(?<![a-zA-ZÀ-ÿ\d])" + re.escape(k) + r"(?![a-zA-ZÀ-ÿ\d])"
            if re.search(pattern, q_low):
                matched_parties.append(party)
                break

    topic_hits: List[Tuple[int, str]] = []
    for topic, keys in TOPIC_KEYWORDS.items():
        hits = 0
        for k in keys:
            pattern = r"(?<![a-zA-ZÀ-ÿ\d])" + re.escape(k) + r"(?![a-zA-ZÀ-ÿ\d])"
            if re.search(pattern, q_low):
                hits += 2 if " " in k else 1
        if hits > 0:
            topic_hits.append((hits, topic))

    topic_hits.sort(key=lambda x: x[0], reverse=True)
    matched_topics = [t for _, t in topic_hits]
    return matched_parties, matched_topics


def _is_poll_query(q_low: str, mode: str = "") -> bool:
    if mode == "sondaggi_trend":
        return True
    return (
        any(w in q_low for w in ["sondagg", "intenzion", "barometro", "elettorali", "proiezion", "stime ai", "istituti demoscop", "house effect", "rosatellum", "soglia del 3", "soglia 3%"]) or
        (any(w in q_low for w in ["voto", "voti", "somma", "totale", "quanto fanno", "quanto hanno", "chi è avanti", "chi vince", "differenziale", "distacco", "percentual", "insieme"]) and
         any(w in q_low for w in ["cdx", "csx", "coalizion", "centrodestra", "centrosinistra", "campo largo", "destra", "sinistra", "partiti", "sondagg", "fdi", "pd", "m5s", "lega", "azione"]))
    )


def _is_coalition_stats_query(q_low: str) -> bool:
    return (
        any(w in q_low for w in ["media", "medie", "coalizion", "campo largo", "centrodestra", "centro destra", "maggioranza e opposizione"]) and
        any(w in q_low for w in ["veridicit", "copertur", "affidabilit", "fattibilit"])
    )


def _is_ranking_query(q_low: str) -> bool:
    asks_rank = any(w in q_low for w in [
        "classifica", "punteggio più alto", "più affidabil", "più veritier", "migliori copertur",
        "peggiori copertur", "chi è più affidabile", "chi ha più coperture", "ranking",
        "quali proposte", "elenca le proposte", "proposte inattuabil", "proposte esagerat",
        "risultano inattuabil", "risultano esagerat", "meno affidabil",
    ])
    mentions_metric = any(w in q_low for w in [
        "veridicit", "copertur", "affidabil", "fattibilit", "inattuabil", "esagerat", "puntegg", "score", "classifica",
    ])
    return asks_rank and mentions_metric


def _is_what_if_simulation_query(q_low: str, mode: str) -> bool:
    if mode == "simulazione_impatto":
        return True
    return any(w in q_low for w in [
        "cosa succederebbe", "che impatto avrebbe", "come influenzerebbe", "da dove prenderebbe i soldi",
        "da dove arriverebbero i soldi", "realisticamente fattibile", "simulazione", "impatto sul mondo",
        "effetti sul pil", "effetti sull'economia", "ipotesi reali", "teorie reali", "su quali ipotesi",
        "su quali teorie", "analizza questa idea", "verifica questa proposta",
    ])


def _resolve_followup_entities(req: ChatQueryRequest, matched_parties: List[str], matched_topics: List[str]) -> Tuple[List[str], List[str]]:
    if not req.history or (matched_parties and matched_topics):
        return matched_parties, matched_topics

    q_low = (req.question or "").lower().strip()
    is_followup = (
        len(q_low.split()) <= 11 or
        any(q_low.startswith(pref) for pref in [
            "e ", "e invece", "e per", "e su", "quanto costa", "quali copertur", "approfondisci",
            "confronta", "invece", "ma ", "perché", "come ", "cosa ne pensa", "da dove", "è fattibile",
        ])
    )
    if not is_followup:
        return matched_parties, matched_topics

    prev_user_texts = []
    for h in reversed(req.history):
        role = h.role if hasattr(h, "role") else (h.get("role", "") if isinstance(h, dict) else "")
        content = h.content if hasattr(h, "content") else (h.get("content", "") if isinstance(h, dict) else "")
        if role == "user" and content:
            prev_user_texts.append(content)
            if len(prev_user_texts) >= 2:
                break

    for prev_q in prev_user_texts:
        prev_parties, prev_topics = detect_entities_and_topics(prev_q)
        if not matched_topics and prev_topics:
            matched_topics = prev_topics[:2]
        if not matched_parties and prev_parties:
            matched_parties = prev_parties[:2]
        if matched_parties and matched_topics:
            break

    return matched_parties, matched_topics


def _trim_history(history: Optional[List[Any]], max_chars: int = 4000) -> List[Dict[str, str]]:
    if not history:
        return []
    trimmed = []
    total_chars = 0
    for h in reversed(history):
        content = h.content if hasattr(h, "content") else (h.get("content", "") if isinstance(h, dict) else "")
        role = h.role if hasattr(h, "role") else (h.get("role", "user") if isinstance(h, dict) else "user")
        if not content:
            continue
        if role == "assistant" and "Benvenuto su **PoliticLens AI" in content:
            continue
        if total_chars + len(content) > max_chars and trimmed:
            break
        trimmed.insert(0, {"role": role, "content": content})
        total_chars += len(content)
        if len(trimmed) >= 10:
            break
    return trimmed


def _generate_contextual_followups(ctx: Dict[str, Any]) -> List[str]:
    """Generates 3 high-value, context-aware follow-up prompts for instant 1-click exploration."""
    parties = ctx.get("matched_parties") or []
    topics = ctx.get("matched_topics") or []
    mode = ctx.get("mode", "comparativo")

    if ctx.get("is_poll_query"):
        return [
            "Quali partiti sono in bilico intorno alla soglia del 3% Rosatellum secondo le stime AI a 90 giorni?",
            "Quanto fanno insieme PD + M5S + AVS + Azione + Italia Viva nei sondaggi attuali?",
            "Come divergono gli istituti SWG, Ipsos, Tecnè e YouTrend sugli House Effects di FdI e PD?",
        ]
    if len(parties) >= 2:
        p1, p2 = parties[0], parties[1]
        t_str = f" su {topics[0]}" if topics else ""
        return [
            f"Da dove prenderebbero i soldi {p1} e {p2} per le loro proposte{t_str} e come impatterebbero sul PIL?",
            f"Quale tra {p1} e {p2} si basa su ipotesi empiriche e teorie economiche più solide?",
            f"Come stanno andando {p1} e {p2} negli ultimi sondaggi e quali sono le proiezioni AI a 90 giorni?",
        ]
    if topics:
        t = topics[0]
        return [
            f"Qual è l'impatto sul mondo reale (conti pubblici, famiglie, imprese) delle principali proposte su {t}?",
            f"Su quali ipotesi teoriche si basano le proposte dei partiti su {t} e quali sono smentite dai dati ISTAT/UPB?",
            f"Confronta Fratelli d'Italia e Partito Democratico in modalità testa a testa su {t}.",
        ]
    if mode == "simulazione_impatto":
        return [
            "Quali proposte politiche attuali hanno il maggior rischio di deficit secondo l'Art. 81 Cost.?",
            "Simula l'impatto sul mondo reale del ritorno al nucleare SMR vs 100% rinnovabili.",
            "Quali partiti hanno la media più alta di affidabilità finanziaria e coperture certificate?",
        ]
    return [
        "Quali sono gli ultimi sondaggi nazionali su 12 istituti e le proiezioni AI a 90 giorni?",
        "Quali proposte politiche risultano esagerate o inattuabili secondo la doppia verifica AI?",
        "Confronta coperture economiche e fondatezza teorica tra Flat Tax 15% e Salario Minimo 9€.",
    ]


async def _retrieve_and_prepare_context(req: ChatQueryRequest, db: Session) -> Dict[str, Any]:
    matched_parties, matched_topics = detect_entities_and_topics(req.question)
    if req.filter_party and req.filter_party != "Tutti" and req.filter_party not in matched_parties:
        matched_parties = [req.filter_party] + matched_parties
    if req.filter_macro_argomento and req.filter_macro_argomento != "Tutti" and req.filter_macro_argomento not in matched_topics:
        matched_topics = [req.filter_macro_argomento] + matched_topics

    matched_parties, matched_topics = _resolve_followup_entities(req, matched_parties, matched_topics)
    query_vec = await get_text_embedding(req.question)

    q_low = req.question.lower()
    mode = (req.mode or "comparativo").strip().lower()
    now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
    years_in_query = re.findall(r"\b(202[2-9]|203[0-9])\b", req.question)
    wants_evolution = any(w in q_low for w in [
        "cambiat", "evoluzione", "evoluta", "storia", "storico", "passat", "ieri", "prima", "tempo",
        "anni", "sviluppo", "precedent", "mutat", "archivio", "futur", "prossim", "sviluppi",
        "aggiornat", "oggi", "nel tempo", "storica", "traiettoria", "presente",
    ] + [str(y) for y in range(2022, now.year + 4)])

    is_poll_q = _is_poll_query(q_low, mode)
    is_coal_stats_q = _is_coalition_stats_query(q_low)
    is_ranking_q = _is_ranking_query(q_low) and not is_coal_stats_q
    is_what_if_q = _is_what_if_simulation_query(q_low, mode) and not is_poll_q and not is_coal_stats_q and not is_ranking_q

    all_parties = {p.name: p for p in db.query(PoliticalParty).all()}
    full_db_proposals = db.query(PoliticalProposal).all()
    all_benchmarks = db.query(InstitutionalBenchmark).all()

    # Optional Live Poll Analytics & AI Forecasts pull (for poll queries OR single/head-to-head party context)
    poll_summary = None
    poll_forecasts = None
    poll_institutes = None
    if is_poll_q:
        from app.ingestion.poll_tracker import PollTrackerAgent
        agent = PollTrackerAgent(db)
        poll_summary = agent.compute_poll_of_polls(window_days=60)
        poll_forecasts = agent.compute_ai_forecasts(days_history=90)
        poll_institutes = agent.get_institutes_matrix()

    # Optional Live Web Augmentation (when explicitly enabled by user)
    web_articles: List[Dict[str, Any]] = []
    if req.enable_web_search and settings.ENABLE_CHAT_WEB_SEARCH:
        try:
            from app.ingestion.universal_web_search import search_multi_source_web
            web_q = f"{req.question} politica Italia"
            web_articles = await asyncio.to_thread(search_multi_source_web, web_q, 4)
        except Exception as we:
            print(f"[RAG Engine] Live web search notice: {we}")

    if is_poll_q or is_coal_stats_q or is_ranking_q:
        return {
            "matched_parties": matched_parties,
            "matched_topics": matched_topics,
            "wants_evolution": wants_evolution,
            "is_poll_query": is_poll_q,
            "is_coalition_stats_query": is_coal_stats_q,
            "is_ranking_query": is_ranking_q,
            "is_what_if_query": False,
            "mode": mode,
            "top_candidates": [],
            "citations": [],
            "all_parties": all_parties,
            "all_proposals": full_db_proposals,
            "all_benchmarks": all_benchmarks,
            "poll_summary": poll_summary,
            "poll_forecasts": poll_forecasts,
            "poll_institutes": poll_institutes,
            "web_articles": web_articles,
            "live_simulation": None,
            "q_low": q_low,
        }

    # Narrow candidate pool when explicit API filters are provided
    candidate_proposals = full_db_proposals
    if req.filter_party and req.filter_party != "Tutti":
        candidate_proposals = [p for p in candidate_proposals if req.filter_party.lower() in p.partito.lower()]
    if req.filter_macro_argomento and req.filter_macro_argomento != "Tutti":
        candidate_proposals = [p for p in candidate_proposals if req.filter_macro_argomento.lower() in p.macro_argomento.lower()]

    # === HYBRID RETRIEVAL: BM25+ (with Italian stemming & synonyms) + 384d Dense Semantic + RRF ===
    bm25_idx = get_bm25_index()
    bm25_docs = [
        (
            p.id,
            f"{p.partito} {p.macro_argomento} {p.dichiarazione_sintesi} "
            f"{p.coperture_dichiarate or ''} {p.fact_check_motivazione or ''} "
            f"{(p.programmatic_statement or '')[:260]}",
        )
        for p in full_db_proposals
    ]
    bm25_idx.build(bm25_docs)
    bm25_scores = bm25_idx.score_query(req.question)

    dense_list: List[Tuple[int, float]] = []
    bm25_list: List[Tuple[int, float]] = []
    prop_by_id: Dict[int, PoliticalProposal] = {}
    for prop in candidate_proposals:
        prop_by_id[prop.id] = prop
        b_sc = bm25_scores.get(prop.id, 0.0)
        if b_sc > 0:
            bm25_list.append((prop.id, b_sc))
        emb = _get_embedding_cached(prop)
        if emb:
            try:
                sim = cosine_similarity(query_vec, emb)
                if sim > 0:
                    dense_list.append((prop.id, sim))
            except Exception:
                pass

    rrf_scores = reciprocal_rank_fusion([bm25_list, dense_list], weights=[1.35, 1.0], k=45)

    # Multi-signal Reranker combining RRF + Entity/Topic Synergy + Mode + Temporal Precision
    scored_proposals: List[Tuple[float, PoliticalProposal]] = []
    for prop in candidate_proposals:
        score = rrf_scores.get(prop.id, 0.0) * 140.0  # Scale RRF (~0.01-0.05 -> 1.4-7.0)
        b_raw = bm25_scores.get(prop.id, 0.0)
        if b_raw > 0:
            score += min(4.5, b_raw * 0.35)

        party_matched = bool(matched_parties and prop.partito in matched_parties)
        if party_matched:
            score += 5.5
        elif req.filter_party and req.filter_party != "Tutti" and req.filter_party.lower() in prop.partito.lower():
            score += 4.5

        topic_matched = bool(matched_topics and prop.macro_argomento in matched_topics)
        if topic_matched:
            score += 5.0 if prop.macro_argomento == matched_topics[0] else 3.5
        elif req.filter_macro_argomento and req.filter_macro_argomento != "Tutti" and req.filter_macro_argomento.lower() in prop.macro_argomento.lower():
            score += 3.5

        if party_matched and topic_matched:
            score += 5.0

        if mode in ("fact_check", "simulazione_impatto"):
            if prop.fact_check_status in ("Esagerato", "Inattuabile", "Fake / Infondato", "Verificato"):
                score += 1.6
            if prop.costo_stimato and "non quantificat" not in prop.costo_stimato.lower():
                score += 0.9

        if prop.timestamp:
            p_year = str(prop.timestamp.year)
            if years_in_query:
                if p_year in years_in_query:
                    score += 3.2
            elif wants_evolution:
                score += 1.0
            else:
                age_days = max(0, (now - prop.timestamp).days)
                if age_days <= 180:
                    score += 1.2
                elif age_days <= 365:
                    score += 0.7
                elif age_days <= 730:
                    score += 0.3

        scored_proposals.append((score, prop))

    scored_proposals.sort(key=lambda x: x[0], reverse=True)

    # Pluralistic & Mode-Aware Candidate Selection (up to 8 best docs)
    top_candidates: List[PoliticalProposal] = []
    if len(matched_parties) >= 2:
        per_party_limit = max(2, 8 // len(matched_parties))
        for mp in matched_parties[:3]:
            p_scored = [(s, p) for s, p in scored_proposals if p.partito == mp]
            if matched_topics:
                in_t = [p for _, p in p_scored if p.macro_argomento in matched_topics]
                out_t = [p for _, p in p_scored if p.macro_argomento not in matched_topics]
                chosen = (in_t + out_t)[:per_party_limit]
            else:
                chosen = [p for _, p in p_scored[:per_party_limit]]
            for p in chosen:
                if p not in top_candidates:
                    top_candidates.append(p)
    elif len(matched_parties) == 1:
        target_party = matched_parties[0]
        party_scored = [(s, p) for s, p in scored_proposals if p.partito == target_party]
        if matched_topics:
            party_in_topic = [p for _, p in party_scored if p.macro_argomento in matched_topics]
            if wants_evolution and len(party_in_topic) > 1:
                by_year = {}
                for p in party_in_topic:
                    yr = p.timestamp.year if p.timestamp else 2025
                    by_year.setdefault(yr, p)
                top_candidates.extend(list(by_year.values())[:4])
            else:
                top_candidates.extend(party_in_topic[:4])
            seen_other = {target_party}
            for _, p in scored_proposals:
                if p.partito not in seen_other and p.macro_argomento in matched_topics and p not in top_candidates:
                    top_candidates.append(p)
                    seen_other.add(p.partito)
                    if len(top_candidates) >= 7:
                        break
        else:
            if wants_evolution and len(party_scored) > 1:
                by_year = {}
                for _, p in party_scored:
                    yr = p.timestamp.year if p.timestamp else 2025
                    by_year.setdefault(yr, p)
                top_candidates = list(by_year.values())[:6]
            else:
                top_candidates = [p for _, p in party_scored[:6]]
    else:
        seen_parties = set()
        for s, p in scored_proposals:
            if s > 2.0 and p.partito not in seen_parties:
                top_candidates.append(p)
                seen_parties.add(p.partito)
                if len(top_candidates) >= 7:
                    break
        if len(top_candidates) < 4:
            for s, p in scored_proposals:
                if s > 1.0 and p not in top_candidates:
                    top_candidates.append(p)
                    if len(top_candidates) >= 6:
                        break

    # Live Dual Verification What-If Simulation when user tests a specific scenario / asks about world impact or assumptions
    live_simulation = None
    if is_what_if_q or (mode in ("simulazione_impatto", "fact_check") and len(req.question.strip()) >= 20):
        sim_party = matched_parties[0] if matched_parties else (top_candidates[0].partito if top_candidates else "Scenario in Analisi")
        sim_topic = matched_topics[0] if matched_topics else (top_candidates[0].macro_argomento if top_candidates else "Fisco")
        sim_cost = top_candidates[0].costo_stimato if top_candidates else None
        sim_cov = top_candidates[0].coperture_dichiarate if top_candidates else None
        live_simulation = run_dual_verification_deterministic(
            partito=sim_party,
            macro_argomento=sim_topic,
            sintesi=req.question if len(req.question) >= 30 and not top_candidates else (
                f"{req.question} — {top_candidates[0].dichiarazione_sintesi}" if top_candidates else req.question
            ),
            costo_stimato=sim_cost,
            coperture_dichiarate=sim_cov,
            raw_text=req.question,
        )

    citations: List[CitationItem] = []
    for p in top_candidates:
        citations.append(
            CitationItem(
                partito=p.partito,
                macro_argomento=p.macro_argomento,
                sintesi=p.dichiarazione_sintesi,
                fonte_titolo=p.fonte_titolo,
                fonte_testata=p.fonte_testata,
                fonte_url=p.fonte_url or "",
                timestamp=p.timestamp.strftime("%d/%m/%Y") if p.timestamp else "Recente",
                fact_check_status=p.fact_check_status,
                truth_score=p.truth_score,
                economic_feasibility_score=getattr(p, "economic_feasibility_score", None),
                economic_feasibility_verdict=getattr(p, "economic_feasibility_verdict", None),
            )
        )
    # Append live web articles as citations if web search was enabled
    for art in web_articles[:3]:
        citations.append(
            CitationItem(
                partito=(art.get("detected_parties") or ["Web Live"])[0],
                macro_argomento=(art.get("detected_topics") or ["Attualità"])[0],
                sintesi=art.get("title", "")[:140],
                fonte_titolo=art.get("title"),
                fonte_testata=f"🌐 {art.get('source_name', 'Web Live')}",
                fonte_url=art.get("url", ""),
                timestamp=art["published_at"].strftime("%d/%m/%Y") if art.get("published_at") else "Live",
                fact_check_status="Fonte Web Live",
            )
        )

    return {
        "matched_parties": matched_parties,
        "matched_topics": matched_topics,
        "wants_evolution": wants_evolution,
        "is_poll_query": False,
        "is_coalition_stats_query": False,
        "is_ranking_query": False,
        "is_what_if_query": is_what_if_q,
        "mode": mode,
        "top_candidates": top_candidates,
        "citations": citations,
        "all_parties": all_parties,
        "all_proposals": full_db_proposals,
        "all_benchmarks": all_benchmarks,
        "poll_summary": poll_summary,
        "poll_forecasts": poll_forecasts,
        "poll_institutes": poll_institutes,
        "web_articles": web_articles,
        "live_simulation": live_simulation,
        "q_low": q_low,
    }


def _render_poll_intelligence_synthesis(ctx: Dict[str, Any], question: str) -> str:
    summary = ctx.get("poll_summary") or {}
    forecasts = ctx.get("poll_forecasts") or {}
    institutes_data = ctx.get("poll_institutes") or {}
    matched_parties = ctx.get("matched_parties") or []
    q_low = ctx.get("q_low", "")

    parties_list = summary.get("parties") or []
    by_code = {p["party_code"]: p for p in parties_list}
    f_by_code = {f["party_code"]: f for f in (forecasts.get("party_forecasts") or [])}

    lines = [
        f"### 📊 Osservatorio Sondaggi Nazionali & Stime AI ({summary.get('active_institutes_count', 12)} Istituti Certificati)\n",
        f"Elaborazione **Poll-of-Polls** su **{summary.get('total_observations', 0)} rilevazioni** "
        f"(emivita 14 giorni, pesatura campionaria `√N/1000` e debiasing Bayesiano degli *House Effects* • aggiornamento: `{summary.get('latest_poll_date', 'Live')}`).\n",
    ]

    # Dynamic Custom Coalition Calculation when user asks sum of 2+ specific parties!
    if len(matched_parties) >= 2 and any(w in q_low for w in ["insieme", "somma", "totale", "quanto fanno", "alleanza", "coalizion", "+"]):
        sel_codes = [PARTY_NAME_TO_CODE[p] for p in matched_parties if p in PARTY_NAME_TO_CODE and PARTY_NAME_TO_CODE[p] in by_code]
        if len(sel_codes) >= 2:
            tot_now = round(sum(by_code[c]["percentage"] for c in sel_codes), 1)
            tot_ci = round(math.sqrt(sum(by_code[c]["margin_of_error"] ** 2 for c in sel_codes)), 1)
            tot_f90 = round(sum(f_by_code[c]["forecast_90d"] for c in sel_codes if c in f_by_code), 1)
            tot_d30 = round(sum(by_code[c]["delta_30d"] for c in sel_codes), 1)
            breakdown = " + ".join(f"**{by_code[c]['party_name']}** (`{by_code[c]['percentage']}%`)" for c in sel_codes)
            lines.append(
                f"> [!IMPORTANT] **Simulazione Coalizione Richiesta:** {breakdown} = **{tot_now}%** "
                f"(IC 95%: `{max(0.0, round(tot_now - tot_ci, 1))}% – {min(100.0, round(tot_now + tot_ci, 1))}%`, "
                f"variazione 30g: `{tot_d30:+.1f} pp`, **stima AI a 90 giorni: {tot_f90}%**).\n"
            )

    # Coalition Summary Table
    coals = summary.get("coalitions") or []
    coal_f_map = {cf["name"]: cf for cf in (forecasts.get("coalition_forecasts") or [])}
    if coals:
        lines.append("#### 🏛️ Consensi & Proiezioni AI per Area Politica")
        lines.append("| Coalizione / Area | Consenso Attuale | IC 95% | Var. 30g | Stima AI +90g |")
        lines.append("| :--- | :---: | :---: | :---: | :---: |")
        for c in coals:
            cf = coal_f_map.get(c["name"])
            f90_str = f"**{cf['forecast_90d']}%** ({cf['delta_90d']:+.1f})" if cf else "N/D"
            lines.append(
                f"| **{c['name']}** | **{c['percentage']}%** | `{c['ci_low']}–{c['ci_high']}%` | `{c['trend_30d']}` | {f90_str} |"
            )
        lines.append("")

    # Top Parties + AI 30/90d Forecasts Table
    target_parties = parties_list[:10]
    if matched_parties:
        mp_codes = {PARTY_NAME_TO_CODE.get(p) for p in matched_parties}
        extra = [p for p in parties_list if p["party_code"] in mp_codes and p not in target_parties]
        target_parties = extra + target_parties[:8]

    lines.append("#### 📈 Principali Partiti: Poll-of-Polls, Margine d'Errore & Stime AI (Damped Holt)")
    lines.append("| Partito | Media AI | IC 95% | Var. 30g | Stima +30g | Stima +90g | Trend AI | Soglia 3% |")
    lines.append("| :--- | :---: | :---: | :---: | :---: | :---: | :--- | :--- |")
    for p in target_parties:
        fc = f_by_code.get(p["party_code"], {})
        lines.append(
            f"| **{p['party_name']}** | **{p['percentage']}%** | `{p['ci_low']}–{p['ci_high']}%` | `{p['trend_30d']}` | "
            f"`{fc.get('forecast_30d', p['percentage'])}%` | **{fc.get('forecast_90d', p['percentage'])}%** | "
            f"{fc.get('momentum_label', 'Stabile')} | {p['rosatellum_status']} |"
        )
    lines.append("")

    # Institute comparison snippet if requested
    if any(w in q_low for w in ["istitut", "house effect", "swg", "ipsos", "youtrend", "tecn", "euromedia", "demopolis"]):
        inst_list = (institutes_data.get("institutes") or [])[:8]
        if inst_list:
            lines.append("#### 🔬 Confronto Istituti Demoscopici & House Effects (Top 8)")
            lines.append("| Istituto (Committente) | Grado | Campione | FdI | PD | M5S | FI | Lega | House Effect FdI/PD |")
            lines.append("| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |")
            for inst in inst_list:
                lv = inst.get("latest_values") or {}
                he = inst.get("house_effects") or {}
                he_str = f"`{he.get('FDI', 0):+.2f}` / `{he.get('PD', 0):+.2f}`"
                lines.append(
                    f"| **{inst['name']}** ({inst.get('commissioner', '')}) | `{inst['reliability_grade']}` | N={inst['sample_size']} | "
                    f"{lv.get('FDI', '-')}% | {lv.get('PD', '-')}% | {lv.get('M5S', '-')}% | {lv.get('FI', '-')}% | {lv.get('LEGA', '-')}% | {he_str} |"
                )
            lines.append("")

    if forecasts.get("ai_briefing"):
        lines.append(f"> [!NOTE] **Analisi & Briefing AI:** {forecasts['ai_briefing']}")

    return "\n".join(lines)


def _render_dual_verification_block(dual: Dict[str, Any], heading: str) -> List[str]:
    econ = dual["economic_analysis"]
    ver = dual["veracity_analysis"]
    wi = econ.get("impatto_mondo_reale") or {}
    dims = ver.get("dimensioni_epistemiche") or {}

    lines = [
        f"### {heading}\n",
        "#### 💰 Verifica 1 — Coperture Economiche, Impatto sul Mondo Reale & Fattibilità Realistica",
        f"- **Verdetto Fattibilità Realistica:** **{econ['verdetto_fattibilita']}** (Score: `{econ['fattibilita_economica_score']}/100` • Copertura finanziaria: `{econ['copertura_percentuale']}%`)",
        f"- **Costo Stimato:** `{econ['costo_stimato']}`"
        + (f" *(incidenza: `{econ['impatto_pil_pct']}% PIL` • `{econ['impatto_manovra_pct']}% di una Manovra ordinaria` • impatto deficit stimato: `+{econ['impatto_deficit_pil_punti']} pp PIL`)*" if econ.get("costo_numerico_mld", 0) > 0 else ""),
        f"- **Da dove arriverebbero i soldi ({econ['classificazione_copertura']}):** {econ['da_dove_arrivano_i_soldi']}",
        "- **Come influenzerebbe il mondo reale:**",
        f"  - *Conti Pubblici & Mercati (Debito/Spread/UE):* {wi.get('conti_pubblici_mercati', '')}",
        f"  - *Famiglie & Lavoro:* {wi.get('famiglie_lavoro', '')}",
        f"  - *Imprese & Competitività:* {wi.get('imprese_economia', '')}",
        f"  - *Servizi, Società & Contesto Internazionale:* {wi.get('servizi_societa_mondo', '')}\n",
        "#### 🧪 Verifica 2 — Veridicità delle Idee & Fondatezza delle Ipotesi/Teorie Reali",
        f"- **Esito Veridicità:** **{ver['status']} ({int(ver['truth_score'])}%)** — *{ver['fondatezza_teorica_label']}*",
        f"- **Profilo Epistemico:** Evidenza Empirica `{dims.get('evidenza_empirica', 70)}/100` • Solidità Teorica `{dims.get('solidita_teoria', 70)}/100` • Coerenza Giuridica `{dims.get('coerenza_giuridica', 75)}/100` • Realismo Operativo `{dims.get('realismo_operativo', 70)}/100`",
    ]
    assumps = ver.get("ipotesi_sottostanti") or []
    if assumps:
        lines.append("- **Ipotesi e teorie sottostanti verificate:**")
        for a in assumps:
            lines.append(f"  - **{a['ipotesi']}** -> `{a['valutazione']}`: {a['spiegazione']}")
    if ver.get("evidenze_a_supporto"):
        lines.append(f"- **Evidenze reali a supporto:** {'; '.join(ver['evidenze_a_supporto'][:2])}")
    if ver.get("evidenze_critiche"):
        lines.append(f"- **Limiti empirici & criticità rilevate:** {'; '.join(ver['evidenze_critiche'][:2])}")
    lines.append("")
    return lines


def _build_deterministic_synthesis(ctx: Dict[str, Any], question: str) -> str:
    top_candidates = ctx["top_candidates"]
    matched_parties = ctx["matched_parties"]
    matched_topics = ctx["matched_topics"]
    wants_evolution = ctx["wants_evolution"]
    all_parties = ctx["all_parties"]
    all_proposals = ctx["all_proposals"]
    q_low = ctx["q_low"]
    mode = ctx.get("mode", "comparativo")
    now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)

    # 1. Precision National Polls, Custom Coalition Sums & AI Forecasts
    if ctx.get("is_poll_query"):
        return _render_poll_intelligence_synthesis(ctx, question)

    # 2. Coalition Truthfulness & Coverage Statistics
    if ctx.get("is_coalition_stats_query"):
        cdx_parties = ["Fratelli d'Italia", "Lega - Salvini Premier", "Forza Italia", "Noi Moderati"]
        cl_parties = ["Partito Democratico", "Movimento 5 Stelle", "Alleanza Verdi e Sinistra", "+Europa", "Partito Socialista Italiano"]
        centro_parties = ["Azione", "Italia Viva", "Partito Liberal Democratico", "ORA!", "Alternativa Popolare"]
        altre_parties = ["Futuro Nazionale", "Sud chiama Nord", "Pace Terra Dignità", "Democrazia Sovrana Popolare", "Rifondazione Comunista", "Potere al Popolo", "Radicali Italiani", "Südtiroler Volkspartei"]

        props_by_pid: Dict[int, List[PoliticalProposal]] = {}
        props_by_name: Dict[str, List[PoliticalProposal]] = {}
        for pr in all_proposals:
            if pr.party_id is not None:
                props_by_pid.setdefault(pr.party_id, []).append(pr)
            props_by_name.setdefault(pr.partito, []).append(pr)

        p_stats = {}
        for p_name, p_obj in all_parties.items():
            props = props_by_pid.get(p_obj.id) or props_by_name.get(p_name, [])
            p_total = len(props)
            if p_total > 0:
                p_truth = round(sum(calculate_proposal_truthfulness_score(pr.fact_check_status, pr.truth_score) for pr in props) / p_total, 1)
                p_cov = round(sum(calculate_financial_coverage_percentage(pr.costo_stimato, pr.coperture_dichiarate, pr.dichiarazione_sintesi) for pr in props) / p_total, 1)
            else:
                p_truth = p_obj.truthfulness_score or 75.0
                p_cov = p_obj.financial_reliability_score or 65.0
            p_stats[p_name] = {"truth": p_truth, "coverage": p_cov, "total": p_total}

        def get_avg(p_list: List[str]) -> Tuple[float, float]:
            m = [p_stats[p] for p in p_list if p in p_stats]
            if not m:
                return 0.0, 0.0
            return round(sum(x["truth"] for x in m) / len(m), 1), round(sum(x["coverage"] for x in m) / len(m), 1)

        cdx_t, cdx_c = get_avg(cdx_parties)
        cl_t, cl_c = get_avg(cl_parties)
        cen_t, cen_c = get_avg(centro_parties)
        alt_t, alt_c = get_avg(altre_parties)

        return "\n".join([
            "### 📊 Medie Ufficiali per Coalizione: Veridicità delle Idee & Coperture Economiche\n",
            "| Area / Coalizione | 🧪 Media Veridicità AI | 💰 Media Coperture Art. 81 | Forze Politiche Mappate |",
            "| :--- | :---: | :---: | :--- |",
            f"| 🔵 **Centrodestra (Maggioranza)** | **{cdx_t}%** | **{cdx_c}%** | FdI, Lega, FI, Noi Moderati |",
            f"| 🔴 **Campo Largo & Centrosinistra** | **{cl_t}%** | **{cl_c}%** | PD, M5S, AVS, +Europa, PSI |",
            f"| 🟡 **Centro & Liberaldemocratici** | **{cen_t}%** | **{cen_c}%** | Azione, Italia Viva, PLD, ORA!, AP |",
            f"| 🟣 **Altre Forze, Sovranisti & Autonomie** | **{alt_t}%** | **{alt_c}%** | FN, ScN, PTD, DSP, PRC, PaP, Radicali, SVP |\n",
            "> [!NOTE] **Metodologia Doppia Verifica:** La veridicità misura la fondatezza empirica, scientifica e giuridica delle ipotesi (ISTAT/IPCC/Costituzione); le coperture misurano la sostenibilità finanziaria ex Art. 81 Cost. e parametri MEF/UPB.",
        ])

    # 2b. Global Party Ranking & Critical Verdicts Intelligence
    if ctx.get("is_ranking_query"):
        asks_critical = any(w in q_low for w in ["inattuabil", "esagerat", "fake"])
        if asks_critical:
            inatt = [p for p in all_proposals if (p.fact_check_status or "").lower() == "inattuabile"]
            esag = [p for p in all_proposals if (p.fact_check_status or "").lower() == "esagerato"]
            crit_lines = [
                "### 🛡️ Audit Doppia Verifica: Proposte Inattuabili ed Esagerate\n",
                f"Su **{len(all_proposals)} dichiarazioni programmatiche censite**, l'audit rileva **{len(inatt)} proposte inattuabili** e **{len(esag)} proposte esagerate**.\n",
            ]
            if inatt:
                crit_lines.append("#### ❌ Proposte Inattuabili (20%)")
                crit_lines.append("| Partito | Tema | Dichiarazione Programmatica | Fattibilità | Motivazione |")
                crit_lines.append("| :--- | :--- | :--- | :---: | :--- |")
                for p in inatt[:10]:
                    s_short = p.dichiarazione_sintesi[:75] + ("..." if len(p.dichiarazione_sintesi) > 75 else "")
                    m_short = (p.fact_check_motivazione or "")[:85] + ("..." if len(p.fact_check_motivazione or "") > 85 else "")
                    f_sc = f"{int(p.economic_feasibility_score)}%" if p.economic_feasibility_score is not None else "Critica"
                    crit_lines.append(f"| **{p.partito}** | {p.macro_argomento} | {s_short} | `{f_sc}` | {m_short} |")
                crit_lines.append("")
            if esag:
                crit_lines.append("#### ⚠️ Principali Proposte Esagerate (45%–50%)")
                crit_lines.append("| Partito | Tema | Dichiarazione Programmatica | Costo Stimato | Verdetto Fattibilità |")
                crit_lines.append("| :--- | :--- | :--- | :--- | :--- |")
                for p in esag[:10]:
                    s_short = p.dichiarazione_sintesi[:75] + ("..." if len(p.dichiarazione_sintesi) > 75 else "")
                    crit_lines.append(f"| **{p.partito}** | {p.macro_argomento} | {s_short} | `{p.costo_stimato}` | {p.economic_feasibility_verdict or 'Critica'} |")
            return "\n".join(crit_lines)

        sort_by_fin = any(w in q_low for w in ["copertur", "finanziar", "bilancio", "fattibilit"]) and "veridicit" not in q_low
        ranked_list = []
        for p_name, p_obj in all_parties.items():
            p_props = [pr for pr in all_proposals if pr.party_id == p_obj.id or pr.partito == p_name]
            n = len(p_props)
            t_sc = round(sum(calculate_proposal_truthfulness_score(pr.fact_check_status, pr.truth_score) for pr in p_props) / n, 1) if n else round(float(p_obj.truthfulness_score or 75.0), 1)
            f_sc = round(sum(calculate_financial_coverage_percentage(pr.costo_stimato, pr.coperture_dichiarate, pr.dichiarazione_sintesi) for pr in p_props) / n, 1) if n else round(float(p_obj.financial_reliability_score or 65.0), 1)
            ranked_list.append({"name": p_name, "coalition": p_obj.coalition, "poll": round(float(p_obj.poll_percentage or 0.0), 1), "truth": t_sc, "fin": f_sc, "count": n})

        ranked_list.sort(key=lambda x: (x["fin"] if sort_by_fin else x["truth"], x["truth"] if sort_by_fin else x["fin"]), reverse=True)
        metric_label = "Affidabilità Coperture MEF (Art. 81 Cost.)" if sort_by_fin else "Veridicità delle Idee & Coperture MEF"
        rk_lines = [
            f"### 🏆 Classifica Oggettiva dei {len(ranked_list)} Partiti — {metric_label}\n",
            f"Graduatoria calcolata in tempo reale su **{len(all_proposals)} dichiarazioni programmatiche** censite:\n",
            "| Pos. | Partito | Area | 🧪 Veridicità | 💰 Coperture MEF | 📊 Sondaggi | Atti |",
            "| :---: | :--- | :--- | :---: | :---: | :---: | :---: |",
        ]
        for idx, item in enumerate(ranked_list, start=1):
            rk_lines.append(f"| **{idx}** | **{item['name']}** | {item['coalition'].split('/')[0].strip()} | **{item['truth']}%** | **{item['fin']}%** | {item['poll']}% | {item['count']} |")
        return "\n".join(rk_lines)

    # 3. Direct What-If / World Impact / Epistemic Assumption Simulation
    if ctx.get("live_simulation") and (ctx.get("is_what_if_query") or not top_candidates):
        sim_lines = _render_dual_verification_block(
            ctx["live_simulation"],
            f"⚖️ Doppia Verifica AI & Simulazione Impatto: {question.strip().rstrip('?')}",
        )
        if top_candidates:
            sim_lines.append("#### 📋 Posizioni Programmatiche Correlate in Archivio")
            for p in top_candidates[:4]:
                sim_lines.append(f"- **{p.partito}** *[{p.macro_argomento}]*: {p.dichiarazione_sintesi} *(Fattibilità: `{p.economic_feasibility_verdict or 'In verifica'}` • Veridicità: `{int(p.truth_score or 75)}%`)*")
        return "\n".join(sim_lines)

    if not top_candidates:
        return (
            "Non sono state rilevate proposte politiche direttamente associate a questa formulazione nell'archivio.\n\n"
            "👉 **Consiglio:** prova a chiedere un tema (*'Salario Minimo'*, *'Flat Tax'*, *'Nucleare SMR'*, *'Sanità'*), "
            "un confronto (*'FdI vs PD'*), una simulazione d'impatto (*'Cosa succederebbe con Quota 41?'*) "
            "oppure gli ultimi sondaggi e proiezioni AI (*'Stime AI sondaggi a 90 giorni'*)."
        )

    is_head_to_head = len(matched_parties) >= 2 or mode == "confronto_diretto"
    topic_str = matched_topics[0] if matched_topics else top_candidates[0].macro_argomento
    mode_badge = {
        "fact_check": "🧪 Verifica Veridicità & Fondatezza Teorica",
        "simulazione_impatto": "💰 Verifica Coperture & Impatto sul Mondo Reale",
        "confronto_diretto": "⚖️ Confronto Testa a Testa",
        "comparativo": "📊 Sintesi Programmatica Comparativa",
    }.get(mode, "📊 Sintesi Istituzionale")

    lines = [f"### {mode_badge}: {question.strip().rstrip('?')}\n"]

    # Executive Comparative Table with BOTH verification scores!
    unique_cand_parties = list(dict.fromkeys(p.partito for p in top_candidates))
    if len(unique_cand_parties) >= 2 and len(top_candidates) >= 2:
        lines.append("#### 📋 Quadro Comparativo Rapido (Doppia Verifica)")
        lines.append("| Partito | Dichiarazione Programmatica | Costo Stimato | 💰 Fattibilità | 🧪 Veridicità |")
        lines.append("| :--- | :--- | :--- | :---: | :---: |")
        for p in top_candidates[:6]:
            s_short = p.dichiarazione_sintesi[:88] + ("..." if len(p.dichiarazione_sintesi) > 88 else "")
            c_short = (p.costo_stimato or "N/D")[:38] + ("..." if len(p.costo_stimato or "") > 38 else "")
            t_sc = int(calculate_proposal_truthfulness_score(p.fact_check_status, p.truth_score))
            e_sc = p.economic_feasibility_score if p.economic_feasibility_score is not None else calculate_financial_coverage_percentage(p.costo_stimato, p.coperture_dichiarate, p.dichiarazione_sintesi)
            lines.append(f"| **{p.partito}** | {s_short} | `{c_short}` | **{int(round(e_sc))}%** | **{t_sc}%** ({p.fact_check_status}) |")
        lines.append("")

    def _format_rich_proposal(p: PoliticalProposal) -> str:
        dt_str = f" ({p.timestamp.strftime('%Y')})" if p.timestamp else ""
        t_score = int(calculate_proposal_truthfulness_score(p.fact_check_status, p.truth_score))
        econ = _safe_json(getattr(p, "economic_analysis_json", None))
        ver = _safe_json(getattr(p, "veracity_analysis_json", None))
        e_score = int(round(econ["fattibilita_economica_score"])) if econ else int(round(calculate_financial_coverage_percentage(p.costo_stimato, p.coperture_dichiarate, p.dichiarazione_sintesi)))
        e_verdict = econ["verdetto_fattibilita"] if econ else "Valutazione MEF"

        parts = [f"- **{p.partito}{dt_str}** *[{p.macro_argomento} • {p.tipo_azione}]*: {p.dichiarazione_sintesi}"]
        parts.append(
            f"  - *Verifica 1 — Coperture & Impatto Reale (`{e_score}%` — {e_verdict}):* Costo `{p.costo_stimato}` • Fondi: *{p.coperture_dichiarate}*"
        )
        if econ and econ.get("impatto_mondo_reale") and mode in ("simulazione_impatto", "confronto_diretto"):
            wi = econ["impatto_mondo_reale"]
            parts.append(f"    - *Impatto Conti/Famiglie/Imprese:* {wi.get('conti_pubblici_mercati', '')[:160]} | {wi.get('famiglie_lavoro', '')[:130]}")
        parts.append(
            f"  - *Verifica 2 — Veridicità & Ipotesi Reali (`{t_score}%` — {p.fact_check_status}):* {p.fact_check_motivazione or ''}"
        )
        if ver and ver.get("ipotesi_sottostanti") and mode == "fact_check":
            first_h = ver["ipotesi_sottostanti"][0]
            parts.append(f"    - *Ipotesi chiave verificata:* {first_h['ipotesi']} -> `{first_h['valutazione']}` ({first_h['spiegazione'][:160]})")
        return "\n".join(parts)

    if is_head_to_head and len(matched_parties) >= 2:
        for mp in matched_parties[:2]:
            mp_props = [p for p in top_candidates if p.partito == mp]
            if mp_props:
                lines.append(f"#### 🏛️ Approfondimento {mp}")
                for p in mp_props:
                    lines.append(_format_rich_proposal(p))
                lines.append("")
    else:
        magg = [p for p in top_candidates if p.partito in {"Fratelli d'Italia", "Lega - Salvini Premier", "Forza Italia", "Noi Moderati"}]
        opp = [p for p in top_candidates if p.partito in {"Partito Democratico", "Movimento 5 Stelle", "Alleanza Verdi e Sinistra", "+Europa", "Partito Socialista Italiano", "Potere al Popolo", "Rifondazione Comunista", "Pace Terra Dignità"}]
        altri = [p for p in top_candidates if p not in magg and p not in opp]

        if magg:
            lines.append("#### 🔵 Maggioranza di Centrodestra")
            lines.extend(_format_rich_proposal(p) for p in magg)
            lines.append("")
        if opp:
            lines.append("#### 🔴 Opposizione & Campo Progressista")
            lines.extend(_format_rich_proposal(p) for p in opp)
            lines.append("")
        if altri:
            lines.append("#### 🟡 Centro Riformista, Autonomie & Altre Forze")
            lines.extend(_format_rich_proposal(p) for p in altri)
            lines.append("")

    # Live Web Augmentation snippet if enabled and articles found
    if ctx.get("web_articles"):
        lines.append("#### 🌐 Riscontri Web Live Integrati")
        for art in ctx["web_articles"][:3]:
            lines.append(f"- **{art.get('source_name', 'Stampa')}**: {art.get('title', '')}")
        lines.append("")

    # Relevant Institutional Benchmarks
    all_benchmarks = ctx.get("all_benchmarks") or []
    topic_bench_map = {
        "Fisco": ["Fisco & Entrate", "Finanza Pubblica"],
        "Lavoro": ["Lavoro", "Finanza Pubblica"],
        "Sanità": ["Sanità", "Finanza Pubblica"],
        "Pensioni": ["Previdenza", "Finanza Pubblica"],
        "Energia": ["Energia & Clima"],
        "Istruzione": ["Istruzione"],
        "Politica Estera": ["Difesa & Esteri", "Finanza Pubblica"],
    }
    target_cats = topic_bench_map.get(topic_str, ["Finanza Pubblica"])
    matched_benches = [b for b in all_benchmarks if b.categoria in target_cats][:3]
    lines.append("#### ⚖️ Benchmark Macroeconomici Ufficiali (ISTAT / MEF / UPB)")
    for b in matched_benches:
        lines.append(f"- **{b.indicatore}**: `{b.valore} {b.unita}` *({b.fonte_istituzionale}, {b.anno_riferimento})*")

    return "\n".join(lines)


def _build_evidence_prompt(ctx: Dict[str, Any], question: str, fallback_text: str) -> str:
    evidence_lines = []
    if ctx.get("is_poll_query"):
        evidence_lines.append(f"DATI UFFICIALI OSSERVATORIO SONDAGGI 12 ISTITUTI & PROIEZIONI AI:\n{fallback_text}\n")
    elif ctx.get("is_coalition_stats_query") or ctx.get("is_ranking_query"):
        evidence_lines.append(f"STATISTICHE E CLASSIFICHE UFFICIALI POLITICLENS:\n{fallback_text}\n")

    if ctx.get("live_simulation"):
        sim = ctx["live_simulation"]
        evidence_lines.append(
            "SIMULAZIONE DOPPIA VERIFICA AI:\n"
            + json.dumps(sim, ensure_ascii=False)[:2400]
            + "\n"
        )

    for p in ctx["top_candidates"]:
        ts_str = p.timestamp.strftime("%m/%Y") if p.timestamp else "N/D"
        t_score = int(calculate_proposal_truthfulness_score(p.fact_check_status, p.truth_score))
        econ = _safe_json(getattr(p, "economic_analysis_json", None))
        ver = _safe_json(getattr(p, "veracity_analysis_json", None))
        econ_brief = ""
        if econ:
            wi = econ.get("impatto_mondo_reale") or {}
            econ_brief = (
                f" | Fattibilità: {econ['fattibilita_economica_score']}/100 ({econ['verdetto_fattibilita']}) "
                f"| Classif. Fondi: {econ['classificazione_copertura']} "
                f"| Impatto Mondo: Conti={wi.get('conti_pubblici_mercati', '')[:120]}; Famiglie={wi.get('famiglie_lavoro', '')[:100]}"
            )
        ver_brief = ""
        if ver and ver.get("ipotesi_sottostanti"):
            ass_txt = "; ".join(f"{a['ipotesi']} [{a['valutazione']}]" for a in ver["ipotesi_sottostanti"][:2])
            ver_brief = f" | Fondatezza: {ver.get('fondatezza_teorica_label', '')} | Ipotesi: {ass_txt}"

        evidence_lines.append(
            f"- [{ts_str}] {p.partito} ({p.macro_argomento}, {p.tipo_azione}): {p.dichiarazione_sintesi} "
            f"[Costo: {p.costo_stimato} | Coperture: {p.coperture_dichiarate}{econ_brief} | "
            f"Veridicità ({t_score}%): {p.fact_check_status} - {p.fact_check_motivazione or ''}{ver_brief}]"
        )

    if ctx.get("web_articles"):
        evidence_lines.append("\nRISCONTRI WEB LIVE RECENTI:")
        for art in ctx["web_articles"][:4]:
            evidence_lines.append(f"- [{art.get('source_name', 'Web')}] {art.get('title', '')}: {art.get('summary', '')[:220]}")

    evidence_text = "\n".join(evidence_lines)
    return (
        f'DOMANDA UTENTE: "{question}"\n'
        f"EVIDENZE VERIFICATE POLITICLENS AI v2:\n"
        f"{evidence_text}\n\n"
        "Rispondi in modo approfondito, neutrale e ben strutturato in italiano, "
        "distinguendo sempre coperture/impatto sul mondo reale dalla veridicità teorico-empirica delle idee."
    )


async def answer_rag_query(req: ChatQueryRequest, db: Session) -> ChatQueryResponse:
    """Standard non-streaming RAG query endpoint."""
    ctx = await _retrieve_and_prepare_context(req, db)
    fallback_text = _build_deterministic_synthesis(ctx, req.question)
    followups = _generate_contextual_followups(ctx)

    provider_info = await llm_provider.get_active_provider_info()
    answer_text = fallback_text
    used_provider = provider_info.get("provider", "deterministic")
    has_evidence = bool(
        ctx["top_candidates"] or ctx.get("is_poll_query") or ctx.get("is_coalition_stats_query")
        or ctx.get("is_ranking_query") or ctx.get("live_simulation") or ctx.get("web_articles")
    )

    if used_provider != "deterministic" and has_evidence:
        messages = _trim_history(req.history)
        messages.append({"role": "user", "content": _build_evidence_prompt(ctx, req.question, fallback_text)})
        try:
            ai_ans, used_provider = await llm_provider.generate_chat(
                messages=messages,
                system_prompt=_build_rag_system_prompt(req.mode),
                fallback_text=fallback_text,
            )
            if ai_ans and len(ai_ans.strip()) > 40:
                answer_text = ai_ans
        except Exception as e:
            print(f"[RAG Engine] LLM generation error: {e}")

    now_year = datetime.datetime.now(datetime.timezone.utc).year
    disclaimer = (
        f"PoliticLens AI v2 opera secondo rigorosa neutralità algoritmica. Le verifiche distinguono coperture/impatto reale "
        f"(MEF, UPB, Art. 81 Cost.) dalla veridicità empirico-teorica delle idee (ISTAT, Eurostat, IPCC, Corte Costituzionale, 2022-{now_year})."
    )

    return ChatQueryResponse(
        answer=answer_text,
        neutrality_disclaimer=disclaimer,
        mode=req.mode or "comparativo",
        citations=ctx["citations"],
        followups=followups,
        provider=used_provider,
    )


async def stream_rag_query(req: ChatQueryRequest, db: Session) -> AsyncGenerator[str, None]:
    """
    Streaming SSE generator with dynamic tool inspection steps, enriched citations,
    real-time tokens, and contextual follow-up suggestions.
    """
    t0 = time.perf_counter()
    yield f"event: step\ndata: {json.dumps({'step': 'retrieval', 'message': '🔍 Ricerca ibrida BM25+ & RRF nell archivio programmatico (2022–2026)...'}, ensure_ascii=False)}\n\n"
    await asyncio.sleep(0.02)

    ctx = await _retrieve_and_prepare_context(req, db)

    if ctx.get("is_poll_query"):
        yield f"event: step\ndata: {json.dumps({'step': 'polls', 'message': '📊 Calcolo Poll-of-Polls su 12 istituti nazionali, House Effects & stime AI +90g...'}, ensure_ascii=False)}\n\n"
    elif ctx.get("live_simulation") or ctx.get("mode") in ("simulazione_impatto", "fact_check"):
        yield f"event: step\ndata: {json.dumps({'step': 'verification', 'message': '⚖️ Esecuzione Doppia Verifica: coperture/impatto mondo reale & fondatezza ipotesi...'}, ensure_ascii=False)}\n\n"
    else:
        yield f"event: step\ndata: {json.dumps({'step': 'fiscal', 'message': '📊 Incrocio vincoli MEF/UPB (Art. 81 Cost.) e benchmark ISTAT/Eurostat...'}, ensure_ascii=False)}\n\n"
    await asyncio.sleep(0.02)

    if ctx.get("web_articles"):
        n_web = len(ctx["web_articles"])
        yield f"event: step\ndata: {json.dumps({'step': 'web', 'message': f'🌐 Integrati {n_web} riscontri web live dalla stampa nazionale...'}, ensure_ascii=False)}\n\n"
        await asyncio.sleep(0.02)

    yield f"event: step\ndata: {json.dumps({'step': 'balancing', 'message': '🛡️ Bilanciamento neutrale multi-schieramento & sintesi AI...'}, ensure_ascii=False)}\n\n"

    citations_data = [c.model_dump() for c in ctx["citations"]]
    yield f"event: citations\ndata: {json.dumps(citations_data, ensure_ascii=False)}\n\n"

    fallback_text = _build_deterministic_synthesis(ctx, req.question)
    followups = _generate_contextual_followups(ctx)
    has_evidence = bool(
        ctx["top_candidates"] or ctx.get("is_poll_query") or ctx.get("is_coalition_stats_query")
        or ctx.get("is_ranking_query") or ctx.get("live_simulation") or ctx.get("web_articles")
    )

    if not has_evidence:
        for word in fallback_text.split(" "):
            yield f"event: token\ndata: {json.dumps({'token': word + ' '}, ensure_ascii=False)}\n\n"
            await asyncio.sleep(0.005)
        yield f"event: followups\ndata: {json.dumps(followups, ensure_ascii=False)}\n\n"
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        yield f"event: done\ndata: {json.dumps({'status': 'completed', 'latency_ms': elapsed_ms})}\n\n"
        return

    messages = _trim_history(req.history)
    messages.append({"role": "user", "content": _build_evidence_prompt(ctx, req.question, fallback_text)})

    async for token in llm_provider.stream_chat(
        messages=messages,
        system_prompt=_build_rag_system_prompt(req.mode),
        fallback_text=fallback_text,
    ):
        yield f"event: token\ndata: {json.dumps({'token': token}, ensure_ascii=False)}\n\n"

    yield f"event: followups\ndata: {json.dumps(followups, ensure_ascii=False)}\n\n"
    provider_info = await llm_provider.get_active_provider_info()
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
    yield f"event: done\ndata: {json.dumps({'status': 'completed', 'provider': provider_info.get('provider'), 'latency_ms': elapsed_ms})}\n\n"
