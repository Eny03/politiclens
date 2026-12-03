"""
National Polls Traceability, Institute Matrix & AI Forecasting API Router (/api/polls).
"""

from typing import Optional, List
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import PollObservation
from app.ingestion.poll_tracker import PollTrackerAgent

router = APIRouter(prefix="/api/polls", tags=["Sondaggi Nazionali & Stime AI"])


@router.get("/summary")
def get_polls_summary(
    window_days: int = Query(60, ge=14, le=180, description="Finestra temporale in giorni per il calcolo Poll-of-Polls"),
    db: Session = Depends(get_db),
):
    """
    Returns the precision national Poll-of-Polls consensus across 12 Italian polling institutes,
    including exponential time-decay weighting, Bayesian House-Effect debiasing, 95% confidence
    intervals, 7d/30d deltas, Rosatellum 3% threshold tracking, and coalition aggregates.
    """
    agent = PollTrackerAgent(db)
    return agent.compute_poll_of_polls(window_days=window_days)


@router.get("/institutes")
def get_polling_institutes_matrix(db: Session = Depends(get_db)):
    """
    Returns all 12 monitored national Italian polling institutes (SWG, Quorum/YouTrend, Ipsos,
    Demopolis, Euromedia, Tecnè, BiDiMedia, Ixè, Noto, EMG, Piepoli, Lab21.01) with their
    latest reported survey values per party, reliability grades, sample sizes, and House Effects.
    """
    agent = PollTrackerAgent(db)
    return agent.get_institutes_matrix()


@router.get("/history")
def get_polls_history(
    days: int = Query(90, ge=14, le=365),
    parties: Optional[str] = Query(None, description="Lista codici partito separati da virgola, es. FDI,PD,M5S,FI,LEGA,AVS,FUTNAZ"),
    db: Session = Depends(get_db),
):
    """Returns weekly Poll-of-Polls historical time-series for interactive trend charts."""
    party_codes: Optional[List[str]] = None
    if parties:
        party_codes = [p.strip().upper() for p in parties.split(",") if p.strip()]
    agent = PollTrackerAgent(db)
    return agent.compute_historical_series(days=days, party_codes=party_codes)


@router.get("/forecasts")
def get_polls_ai_forecasts(
    days_history: int = Query(90, ge=30, le=365),
    db: Session = Depends(get_db),
):
    """
    Returns AI Statistical Forecasts & Trend Analysis:
    - Damped Holt Linear Trend 30/60/90-day projections with 95% uncertainty bands
    - Party momentum, volatility, weekly velocity, Rosatellum 3% tracker
    - Coalition 90-day projections & AI executive polling briefing
    """
    agent = PollTrackerAgent(db)
    return agent.compute_ai_forecasts(days_history=days_history)


@router.get("/observations")
def list_poll_observations(
    institute: Optional[str] = Query(None, description="Filtra per codice istituto (es. SWG, IPSOS, YOUTREND)"),
    party: Optional[str] = Query(None, description="Filtra per codice partito (es. FDI, PD, M5S)"),
    only_live: bool = Query(False, description="Mostra solo rilevazioni acquisite live dal web"),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    """Returns the full traceable audit log of individual survey observations across all national institutes."""
    agent = PollTrackerAgent(db)  # ensures registry & baseline initialized
    _ = agent
    q = db.query(PollObservation)
    if institute and institute.upper() != "TUTTI":
        q = q.filter(PollObservation.institute_code.ilike(institute.strip()))
    if party and party.upper() != "TUTTI":
        q = q.filter(PollObservation.party_code.ilike(party.strip()))
    if only_live:
        q = q.filter(PollObservation.is_verified_live == 1)

    total = q.count()
    rows = q.order_by(PollObservation.poll_date.desc(), PollObservation.id.desc()).offset(offset).limit(limit).all()
    return {
        "total": total,
        "observations": [
            {
                "id": r.id,
                "institute_code": r.institute_code,
                "institute_name": r.institute_name,
                "commissioner": r.commissioner,
                "party_code": r.party_code,
                "party_name": r.party_name,
                "percentage": r.percentage,
                "sample_size": r.sample_size,
                "margin_of_error": r.margin_of_error,
                "methodology": r.methodology,
                "poll_date": r.poll_date.strftime("%Y-%m-%d") if r.poll_date else None,
                "source_url": r.source_url,
                "source_title": r.source_title,
                "is_verified_live": bool(r.is_verified_live),
            }
            for r in rows
        ],
    }


@router.post("/sync")
def sync_national_polls(db: Session = Depends(get_db)):
    """
    Triggers live web scraping across Italian polling institutes, recomputes the debiased
    Poll-of-Polls consensus & AI forecasts, updates party scores, and logs to AuditLog.
    """
    agent = PollTrackerAgent(db)
    updated = agent.update_all_party_polls()
    summary = agent.compute_poll_of_polls(window_days=60)
    return {
        "status": "SUCCESS",
        "message": f"Osservatorio sondaggi sincronizzato su {summary['active_institutes_count']} istituti nazionali ({summary['total_observations']} rilevazioni).",
        "updated_parties_count": len(updated),
        "summary": summary,
    }
