import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, Float, Index
from sqlalchemy.orm import relationship
from app.database import Base

def utcnow():
    """Returns timezone-naive UTC timestamp for standard DB persistence."""
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)

class PoliticalParty(Base):
    __tablename__ = "political_parties"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(50), unique=True, index=True) # e.g. "FDI", "PD", "M5S", "LEGA", "FI", "AVS", "AZ", "IV", "PIUEU"
    name = Column(String(100), nullable=False, unique=True)
    coalition = Column(String(100), nullable=False) # "Centrodestra", "Centrosinistra", "Movimento 5 Stelle", "Centro / Civici", "Altro"
    leader = Column(String(100), nullable=True)
    color = Column(String(20), default="#3b82f6") # Hex color for UI representation
    official_website = Column(String(255), nullable=True)
    description = Column(Text, nullable=True)
    dossier_ai = Column(Text, nullable=True)
    poll_percentage = Column(Float, default=0.0)
    previous_poll_percentage = Column(Float, default=0.0)
    poll_trend = Column(String(20), default="stabile")
    poll_sources = Column(String(255), default="Media YouTrend/AGI, SWG, Ipsos, Tecnè, Noto")
    last_poll_date = Column(DateTime, nullable=True)
    truthfulness_score = Column(Float, default=0.0)
    financial_reliability_score = Column(Float, default=0.0)
    created_at = Column(DateTime, default=utcnow)

    proposals = relationship("PoliticalProposal", back_populates="party_rel")
    poll_history = relationship("PollMeasurement", back_populates="party_rel", order_by="desc(PollMeasurement.wave_date)")

class PollMeasurement(Base):
    __tablename__ = "poll_measurements"

    id = Column(Integer, primary_key=True, index=True)
    party_id = Column(Integer, ForeignKey("political_parties.id"), nullable=True)
    party_code = Column(String(50), index=True)
    party_name = Column(String(100), nullable=True)
    percentage = Column(Float, nullable=False)
    previous_percentage = Column(Float, default=0.0)
    delta = Column(Float, default=0.0)
    trend = Column(String(20), default="stabile")
    institutes = Column(String(500), nullable=True)
    wave_date = Column(DateTime, default=utcnow, index=True)

    party_rel = relationship("PoliticalParty", back_populates="poll_history")


class PollInstitute(Base):
    __tablename__ = "poll_institutes"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(50), unique=True, index=True, nullable=False)
    name = Column(String(120), unique=True, nullable=False)
    commissioner = Column(String(150), nullable=True)  # e.g. "Tg La7", "Corriere della Sera", "Mediaset"
    methodology = Column(String(80), default="CATI/CAWI")
    reliability_weight = Column(Float, default=1.0)    # 0.75 - 1.25 historical accuracy weight
    reliability_grade = Column(String(10), default="A")
    default_sample_size = Column(Integer, default=1000)
    official_website = Column(String(255), nullable=True)
    is_agcom_registered = Column(Integer, default=1)
    created_at = Column(DateTime, default=utcnow)


class PollObservation(Base):
    __tablename__ = "poll_observations"

    id = Column(Integer, primary_key=True, index=True)
    institute_code = Column(String(50), index=True, nullable=False)
    institute_name = Column(String(120), nullable=False)
    commissioner = Column(String(150), nullable=True)
    party_code = Column(String(50), index=True, nullable=False)
    party_name = Column(String(100), nullable=True)
    percentage = Column(Float, nullable=False)
    sample_size = Column(Integer, default=1000)
    margin_of_error = Column(Float, default=3.1)
    methodology = Column(String(80), default="CATI/CAWI")
    poll_date = Column(DateTime, default=utcnow, index=True)
    source_url = Column(String(1000), nullable=True, default="")
    source_title = Column(String(500), nullable=True)
    is_verified_live = Column(Integer, default=0)
    observation_hash = Column(String(64), unique=True, index=True, nullable=True)
    created_at = Column(DateTime, default=utcnow)

    __table_args__ = (
        Index("ix_poll_obs_party_date", "party_code", "poll_date"),
        Index("ix_poll_obs_inst_date", "institute_code", "poll_date"),
    )


class PoliticalProposal(Base):
    __tablename__ = "political_proposals"

    id = Column(Integer, primary_key=True, index=True)
    party_id = Column(Integer, ForeignKey("political_parties.id"), nullable=True)
    partito = Column(String(100), index=True, nullable=False) # Normalized party name
    macro_argomento = Column(String(100), index=True, nullable=False) # "Economia", "Energia", "Ambiente", "Diritti Civili", "Esteri", "Lavoro", "Sanità", "Istruzione", etc.
    dichiarazione_sintesi = Column(Text, nullable=False)
    programmatic_statement = Column(Text, nullable=True) # Extended formal programmatic manifesto reformulation (JSON or text)
    tipo_azione = Column(String(100), nullable=False) # "Proposta di legge", "Dichiarazione programmatica", "Opposizione", "Emendamento"
    
    # Verifica 1: Impatto Economico, Coperture & Mondo Reale
    costo_stimato = Column(String(100), default="Non quantificato")
    coperture_dichiarate = Column(Text, default="Non specificate")
    fattibilita_finanziaria = Column(Text, nullable=True)
    economic_feasibility_score = Column(Float, nullable=True) # 0.0 to 100.0
    economic_feasibility_verdict = Column(String(80), nullable=True)
    economic_analysis_json = Column(Text, nullable=True) # Full structured Verifica 1 JSON
    
    # Verifica 2: Veridicità delle Idee & Fondatezza Empirico-Teorica
    fact_check_status = Column(String(50), default="In attesa di copertura", index=True)
    fact_check_motivazione = Column(Text, nullable=True)
    fact_check_fonte = Column(String(500), nullable=True)
    truth_score = Column(Float, default=75.0) # Voto di veridicità a salti del 5% (0.0 to 100.0)
    veracity_analysis_json = Column(Text, nullable=True) # Full structured Verifica 2 JSON
    
    # Metadata & Tracking
    fonte_url = Column(String(1000), nullable=True, default="")
    fonte_titolo = Column(String(500), nullable=True)
    fonte_testata = Column(String(200), nullable=True)
    raw_text = Column(Text, nullable=True)
    evidence_sources_json = Column(Text, nullable=True) # Corroborating web sources JSON array
    content_hash = Column(String(64), unique=True, index=True, nullable=True)
    
    # Semantic Search Embedding (Vector serialized as JSON string or pgvector)
    embedding = Column(Text, nullable=True)
    
    timestamp = Column(DateTime, default=utcnow, index=True)
    created_at = Column(DateTime, default=utcnow)

    party_rel = relationship("PoliticalParty", back_populates="proposals")

    __table_args__ = (
        Index("ix_proposals_partito_macro_argomento", "partito", "macro_argomento"),
    )

class IngestionLog(Base):
    __tablename__ = "ingestion_logs"

    id = Column(Integer, primary_key=True, index=True)
    source_name = Column(String(200), nullable=False)
    source_url = Column(String(1000), nullable=False)
    articles_found = Column(Integer, default=0)
    proposals_extracted = Column(Integer, default=0)
    status = Column(String(50), default="SUCCESS") # "SUCCESS", "PARTIAL", "FAILED"
    log_message = Column(Text, nullable=True)
    timestamp = Column(DateTime, default=utcnow)

class InstitutionalBenchmark(Base):
    __tablename__ = "institutional_benchmarks"

    id = Column(Integer, primary_key=True, index=True)
    categoria = Column(String(100), nullable=False) # e.g. "Finanza Pubblica", "Sanità", "Occupazione", "Energia"
    indicatore = Column(String(200), nullable=False)
    valore = Column(Float, nullable=False)
    unita = Column(String(50), nullable=False) # e.g. "Miliardi €", "% PIL", "Unità", "%"
    fonte_istituzionale = Column(String(200), nullable=False) # "ISTAT", "Banca d'Italia", "Corte dei Conti", "Eurostat", "MEF"
    anno_riferimento = Column(Integer, nullable=False)
    descrizione = Column(Text, nullable=True)
    url_fonte = Column(String(500), nullable=True)

class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    event_type = Column(String(50), nullable=False, index=True) # "POLL_UPDATE", "PROPOSAL_CREATED", "PROPOSAL_UPDATED", "FACT_CHECK_AUDIT", "INGESTION_SCAN", "BENCHMARK_SYNC"
    entity_type = Column(String(50), nullable=False, index=True) # "party", "proposal", "benchmark", "source"
    entity_id = Column(String(100), nullable=True)
    entity_name = Column(String(255), nullable=False)
    old_value = Column(Text, nullable=True)
    new_value = Column(Text, nullable=True)
    agent_responsible = Column(String(100), nullable=False, default="System") # "PollTrackerAgent", "PolicyDistillerAgent", "FiscalAuditorAgent", "ReconciliationAgent", "System"
    details = Column(Text, nullable=True)
    timestamp = Column(DateTime, default=utcnow, index=True)

class VisitorLog(Base):
    __tablename__ = "visitor_logs"

    id = Column(Integer, primary_key=True, index=True)
    ip_address = Column(String(100), nullable=False, index=True)
    path = Column(String(500), nullable=False, index=True)
    method = Column(String(10), default="GET")
    user_agent = Column(String(500), nullable=True)
    device_type = Column(String(50), default="Desktop") # "Desktop", "Smartphone", "Tablet", "Bot / Crawler"
    browser = Column(String(100), default="Altro")       # "Google Chrome", "Mozilla Firefox", "Apple Safari", "Microsoft Edge", "Altro"
    os_name = Column(String(100), default="Sconosciuto") # "Windows", "macOS", "iOS", "Android", "Linux", "Sconosciuto"
    country = Column(String(100), nullable=True)
    timestamp = Column(DateTime, default=utcnow, index=True)


