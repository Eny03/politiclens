import json
import datetime
from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import or_, extract
from app.database import get_db
from app.models import PoliticalProposal, PoliticalParty, AuditLog
from app.schemas import PoliticalProposalDetail, CustomIdeaAnalysisRequest
from app.api.admin import verify_admin_access

router = APIRouter(prefix="/api/proposals", tags=["Proposte e Posizioni Politiche"])


def _safe_json_loads(raw: Optional[str]) -> Any:
    if not raw:
        return None
    if not isinstance(raw, str):
        return raw
    try:
        return json.loads(raw)
    except Exception:
        return raw


def serialize_proposal_detail(p: PoliticalProposal, party_color: str = "#3b82f6") -> PoliticalProposalDetail:
    """Serializes a PoliticalProposal ORM record with unpacked Dual Verification & Programmatic Declaration."""
    detail = PoliticalProposalDetail.model_validate(p)
    detail.party_color = party_color
    detail.programmatic_statement = _safe_json_loads(getattr(p, "programmatic_statement", None))
    detail.economic_analysis = _safe_json_loads(getattr(p, "economic_analysis_json", None))
    detail.veracity_analysis = _safe_json_loads(getattr(p, "veracity_analysis_json", None))
    ev = _safe_json_loads(getattr(p, "evidence_sources_json", None))
    detail.evidence_sources = ev if isinstance(ev, list) else None

    # On-the-fly deterministic enrichment if record predates v2 migration
    if detail.economic_analysis is None or detail.veracity_analysis is None:
        from app.ai.verification_engine import run_dual_verification_deterministic
        dual = run_dual_verification_deterministic(
            partito=p.partito,
            macro_argomento=p.macro_argomento,
            sintesi=p.dichiarazione_sintesi,
            costo_stimato=p.costo_stimato,
            coperture_dichiarate=p.coperture_dichiarate,
            raw_text=p.raw_text or "",
            tipo_azione=p.tipo_azione or "",
        )
        if detail.economic_analysis is None:
            detail.economic_analysis = dual["economic_analysis"]
            detail.economic_feasibility_score = dual["economic_analysis"]["fattibilita_economica_score"]
            detail.economic_feasibility_verdict = dual["economic_analysis"]["verdetto_fattibilita"]
        if detail.veracity_analysis is None:
            detail.veracity_analysis = dual["veracity_analysis"]

    if detail.programmatic_statement is None:
        from app.ai.programmatic_reformulator import build_programmatic_declaration_deterministic
        detail.programmatic_statement = build_programmatic_declaration_deterministic(
            partito=p.partito,
            macro_argomento=p.macro_argomento,
            sintesi=p.dichiarazione_sintesi,
            tipo_azione=p.tipo_azione or "Dichiarazione programmatica",
            raw_text=p.raw_text or "",
            fonte_testata=p.fonte_testata,
            fonte_titolo=p.fonte_titolo,
        )

    return detail


@router.get("", response_model=List[PoliticalProposalDetail])
def get_proposals(
    party: Optional[str] = Query(None, description="Filtra per nome partito o codice"),
    topic: Optional[str] = Query(None, description="Filtra per macro-argomento"),
    status: Optional[str] = Query(None, description="Filtra per fact_check_status"),
    action_type: Optional[str] = Query(None, description="Filtra per tipo_azione"),
    year: Optional[int] = Query(None, description="Filtra per anno di pubblicazione (dal 2022 in poi)"),
    search: Optional[str] = Query(None, description="Ricerca testuale nella sintesi o coperture"),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    """Returns filtered political proposals with pagination, programmatic declaration, and dual verification."""
    query = db.query(PoliticalProposal)

    if party:
        query = query.filter(PoliticalProposal.partito.ilike(f"%{party}%"))
    if topic:
        query = query.filter(PoliticalProposal.macro_argomento.ilike(f"%{topic}%"))
    if status:
        query = query.filter(PoliticalProposal.fact_check_status.ilike(status.strip()))
    if action_type:
        query = query.filter(PoliticalProposal.tipo_azione.ilike(f"%{action_type}%"))
    if year:
        query = query.filter(extract("year", PoliticalProposal.timestamp) == year)
    if search:
        query = query.filter(
            or_(
                PoliticalProposal.dichiarazione_sintesi.ilike(f"%{search}%"),
                PoliticalProposal.coperture_dichiarate.ilike(f"%{search}%"),
                PoliticalProposal.fattibilita_finanziaria.ilike(f"%{search}%"),
                PoliticalProposal.fact_check_motivazione.ilike(f"%{search}%"),
            )
        )

    proposals = query.order_by(PoliticalProposal.timestamp.desc()).offset(offset).limit(limit).all()
    parties_map = {p.name.lower(): p.color for p in db.query(PoliticalParty).all()}

    return [
        serialize_proposal_detail(p, parties_map.get(p.partito.lower(), "#3b82f6"))
        for p in proposals
    ]


@router.post("/analyze-idea")
async def analyze_custom_idea(req: CustomIdeaAnalysisRequest):
    """
    Live Civic AI Analyzer: takes ANY political idea, news statement, or proposal text,
    reformulates it into a formal Dichiarazione Programmatica, and runs BOTH verifications:
    1. Coperture economiche, da dove arriverebbero i soldi, impatto sul mondo reale e fattibilità realistica
    2. Veridicità delle idee (fondatezza empirica, scientifica, economica e giuridica delle ipotesi sottostanti)
    """
    from app.ai.verification_engine import analyze_custom_idea_full
    return await analyze_custom_idea_full(
        idea_text=req.idea_text,
        partito=req.partito,
        macro_argomento=req.macro_argomento,
        coperture_dichiarate=req.coperture_dichiarate,
        costo_stimato=req.costo_stimato,
    )


@router.post("/audit-cleanup")
def run_quality_cleanup(auth: bool = Depends(verify_admin_access), db: Session = Depends(get_db)):
    """Triggers the QualityGatekeeperAgent to audit and purge invalid proposals, event titles or URL noise."""
    from app.ai.proposal_validator import purge_and_audit_invalid_proposals
    res = purge_and_audit_invalid_proposals(db)
    return {
        "status": "SUCCESS",
        "message": f"Bonifica completata: {res['deleted_count']} rimosse, {res['cleaned_count']} riformulate.",
        "details": res,
    }


@router.get("/{proposal_id}", response_model=PoliticalProposalDetail)
def get_proposal_by_id(proposal_id: int, db: Session = Depends(get_db)):
    """Returns a single proposal by ID with full Programmatic Declaration and Dual Verification."""
    p = db.query(PoliticalProposal).filter(PoliticalProposal.id == proposal_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Proposta non trovata")

    party = db.query(PoliticalParty).filter(PoliticalParty.id == p.party_id).first() if p.party_id else None
    return serialize_proposal_detail(p, party.color if party else "#3b82f6")


@router.post("/{proposal_id}/reverify", response_model=PoliticalProposalDetail)
async def reverify_proposal_with_ai(proposal_id: int, db: Session = Depends(get_db)):
    """
    Runs a fresh Hybrid AI Programmatic Reformulation + Dual Verification pass
    (Economic Coverage & Real-World Impact + Epistemic Veracity of Assumptions)
    on an existing proposal and persists the upgraded assessment.
    """
    from app.ai.programmatic_reformulator import reformulate_as_programmatic_declaration
    from app.ai.verification_engine import run_dual_verification

    p = db.query(PoliticalProposal).filter(PoliticalProposal.id == proposal_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Proposta non trovata")

    prog = await reformulate_as_programmatic_declaration(
        partito=p.partito,
        macro_argomento=p.macro_argomento,
        sintesi=p.dichiarazione_sintesi,
        tipo_azione=p.tipo_azione or "Dichiarazione programmatica",
        raw_text=p.raw_text or "",
        fonte_testata=p.fonte_testata,
        fonte_titolo=p.fonte_titolo,
        use_llm=True,
    )
    dual = await run_dual_verification(
        partito=p.partito,
        macro_argomento=p.macro_argomento,
        sintesi=p.dichiarazione_sintesi,
        costo_stimato=p.costo_stimato,
        coperture_dichiarate=p.coperture_dichiarate,
        raw_text=p.raw_text or "",
        tipo_azione=p.tipo_azione or "",
        use_llm=True,
    )

    econ = dual["economic_analysis"]
    ver = dual["veracity_analysis"]
    old_status = p.fact_check_status

    p.programmatic_statement = json.dumps(prog, ensure_ascii=False)
    p.costo_stimato = econ["costo_stimato"]
    p.coperture_dichiarate = econ["coperture_dichiarate"]
    p.fattibilita_finanziaria = econ["sintesi_fattibilita"]
    p.economic_feasibility_score = econ["fattibilita_economica_score"]
    p.economic_feasibility_verdict = econ["verdetto_fattibilita"]
    p.economic_analysis_json = json.dumps(econ, ensure_ascii=False)

    p.fact_check_status = ver["status"]
    p.fact_check_motivazione = ver["sintesi_veridicita"]
    if ver.get("fonti_verifica"):
        p.fact_check_fonte = ver["fonti_verifica"][0]
    p.truth_score = ver["truth_score"]
    p.veracity_analysis_json = json.dumps(ver, ensure_ascii=False)

    db.add(
        AuditLog(
            event_type="modifica",
            entity_type="programma",
            entity_id=str(p.id),
            entity_name=f"{p.partito}: {p.macro_argomento}",
            old_value=f"Status: {old_status}",
            new_value=f"Veridicità {ver['truth_score']:.0f}% ({ver['status']}) • Fattibilità {econ['fattibilita_economica_score']:.0f}% ({econ['verdetto_fattibilita']})",
            agent_responsible=f"DualVerificationAgent ({dual.get('verified_by', 'v2')})",
            details=f"Ri-verifica approfondita (Coperture + Impatto Mondo Reale + Fondatezza Teorica) per ID {p.id}: '{p.dichiarazione_sintesi[:90]}'.",
            timestamp=datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None),
        )
    )
    db.commit()
    db.refresh(p)

    party = db.query(PoliticalParty).filter(PoliticalParty.id == p.party_id).first() if p.party_id else None
    return serialize_proposal_detail(p, party.color if party else "#3b82f6")


@router.delete("/{proposal_id}")
def delete_proposal_by_id(proposal_id: int, auth: bool = Depends(verify_admin_access), db: Session = Depends(get_db)):
    """Deletes an invalid proposal by ID and registers an audit log entry."""
    p = db.query(PoliticalProposal).filter(PoliticalProposal.id == proposal_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Proposta non trovata")

    stmt = p.dichiarazione_sintesi
    db.add(
        AuditLog(
            event_type="cancellazione",
            entity_type="programma",
            entity_id=str(p.id),
            entity_name=f"{p.partito}: {p.macro_argomento}",
            old_value=stmt[:90] + "..." if len(stmt) > 90 else stmt,
            new_value=None,
            agent_responsible="QualityGatekeeperAgent",
            details=f"Cancellata proposta non conforme alle linee guida di policy (ID {p.id}): '{stmt}'.",
            timestamp=datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None),
        )
    )
    db.delete(p)
    db.commit()
    return {"success": True, "deleted_id": proposal_id}
