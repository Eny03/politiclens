export const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || "";

export interface PoliticalParty {
  id: number;
  code: string;
  name: string;
  coalition: string;
  leader?: string;
  color: string;
  official_website?: string;
  description?: string;
  dossier_ai?: string;
  poll_percentage?: number;
  previous_poll_percentage?: number;
  poll_trend?: string;
  poll_sources?: string;
  last_poll_date?: string;
  truthfulness_score?: number;
  financial_reliability_score?: number;
  proposals_count: number;
}

export interface AIDossierPillar {
  tema: string;
  proposta_chiave: string;
  tipo_azione: string;
  costo: string;
  coperture: string;
  status_verifica: string;
  motivazione: string;
  fonte_url: string;
  fonte_testata: string;
}

export interface AIDossierQuote {
  data: string;
  titolo: string;
  dichiarazione: string;
  fonte: string;
  url: string;
}

export interface AIDossierData {
  partito_nome: string;
  partito_codice: string;
  coalizione: string;
  leader?: string;
  sintesi_strategica: string;
  evoluzione_storica_legislatura?: { periodo: string; sintesi: string }[];
  punti_di_forza?: string;
  criticita_osservatorio?: string;
  score_affidabilita: string;
  statistiche_atti: {
    totale_atti: number;
    verificati: number;
    in_attesa_copertura: number;
    esagerati_o_non_quantificati: number;
  };
  pilastri_programmatici: AIDossierPillar[];
  valutazione_finanziaria: {
    score_fattibilita: string;
    atti_quantificati: string;
    impegno_economico_stimato?: string;
    analisi_coperture: string;
  };
  dichiarazioni_recenti_web: AIDossierQuote[];
  parametri_macro_confronto: Record<string, string>;
  ultimo_aggiornamento_web: string;
}

export interface ProgrammaticStatement {
  titolo_programmatico: string;
  dichiarazione_programmatica: string;
  strumento_attuativo?: string;
  destinatari?: string;
  orizzonte_temporale?: string;
  parametri_chiave?: string[];
  evidenza_originale?: string;
  fonte_originale?: string;
  reformulated_by?: string;
}

export interface EconomicWorldImpact {
  conti_pubblici_mercati: string;
  famiglie_lavoro: string;
  imprese_economia: string;
  servizi_societa_mondo: string;
}

export interface EconomicAnalysis {
  costo_stimato: string;
  costo_numerico_mld: number;
  impatto_pil_pct: number;
  impatto_manovra_pct: number;
  impatto_deficit_pil_punti: number;
  coperture_dichiarate: string;
  classificazione_copertura: string;
  da_dove_arrivano_i_soldi: string;
  copertura_percentuale: number;
  fattibilita_economica_score: number;
  verdetto_fattibilita: string;
  impatto_mondo_reale: EconomicWorldImpact;
  sintesi_fattibilita: string;
  fonti_economiche?: string[];
}

export interface EpistemicAssumption {
  ipotesi: string;
  valutazione: string;
  spiegazione: string;
}

export interface VeracityAnalysis {
  status: string;
  truth_score: number;
  fondatezza_teorica_label: string;
  dimensioni_epistemiche: {
    evidenza_empirica: number;
    solidita_teoria: number;
    coerenza_giuridica: number;
    realismo_operativo: number;
  };
  ipotesi_sottostanti: EpistemicAssumption[];
  evidenze_a_supporto: string[];
  evidenze_critiche: string[];
  sintesi_veridicita: string;
  fonti_verifica?: string[];
}

export interface EvidenceSourceItem {
  title: string;
  source: string;
  url: string;
  date?: string;
}

export interface PoliticalProposal {
  id: number;
  party_id?: number;
  partito: string;
  macro_argomento: string;
  dichiarazione_sintesi: string;
  programmatic_statement?: ProgrammaticStatement | string | null;
  tipo_azione: string;
  costo_stimato: string;
  coperture_dichiarate: string;
  fattibilita_finanziaria?: string;
  economic_feasibility_score?: number | null;
  economic_feasibility_verdict?: string | null;
  economic_analysis?: EconomicAnalysis | null;
  fact_check_status: string;
  fact_check_motivazione?: string;
  fact_check_fonte?: string;
  truth_score?: number;
  veracity_analysis?: VeracityAnalysis | null;
  fonte_url: string;
  fonte_titolo?: string;
  fonte_testata?: string;
  raw_text?: string;
  evidence_sources?: EvidenceSourceItem[] | null;
  timestamp: string;
  created_at: string;
  party_color?: string;
}

export interface CustomIdeaAnalysisResponse {
  partito: string;
  macro_argomento: string;
  programmatic_declaration: ProgrammaticStatement;
  economic_analysis: EconomicAnalysis;
  veracity_analysis: VeracityAnalysis;
  verified_by: string;
}

export interface ComparisonCell {
  partito: string;
  party_color: string;
  proposals: PoliticalProposal[];
  sintesi_posizione: string;
  stance_type: string;
}

export interface TopicComparisonRow {
  macro_argomento: string;
  argomento_dettaglio?: string;
  parties: Record<string, ComparisonCell>;
}

export interface ComparisonMatrixResponse {
  macro_argomenti: string[];
  partiti: PoliticalParty[];
  matrix: TopicComparisonRow[];
}

export interface CitationItem {
  partito: string;
  macro_argomento: string;
  sintesi: string;
  fonte_titolo?: string;
  fonte_testata?: string;
  fonte_url: string;
  timestamp: string;
  fact_check_status: string;
  truth_score?: number | null;
  economic_feasibility_score?: number | null;
  economic_feasibility_verdict?: string | null;
}

export interface ChatQueryResponse {
  answer: string;
  neutrality_disclaimer: string;
  mode: string;
  citations: CitationItem[];
  followups?: string[];
  provider?: string;
}

export interface InstitutionalBenchmark {
  id: number;
  categoria: string;
  indicatore: string;
  valore: number;
  unita: string;
  fonte_istituzionale: string;
  anno_riferimento: number;
  descrizione?: string;
  url_fonte?: string;
}

export interface PartyRankingItem {
  name: string;
  code: string;
  color: string;
  coalition: string;
  leader?: string;
  poll_percentage: number;
  previous_poll_percentage?: number;
  poll_trend: string;
  last_poll_date?: string;
  truthfulness_score: number;
  truthfulness_tier?: { min_score: number; tier: string; label: string; desc: string };
  financial_reliability_score: number;
  proposals_count: number;
}

export interface StatsOverview {
  total_proposals: number;
  total_parties: number;
  total_sources_monitored: number;
  proposals_by_party: Record<string, number>;
  proposals_by_topic: Record<string, number>;
  fact_check_distribution: Record<string, number>;
  quantified_cost_percentage: number;
  average_truthfulness?: number;
  average_financial_feasibility?: number;
  truthfulness_trend?: string;
  feasibility_trend?: string;
  coalition_truthfulness?: Record<string, number>;
  party_rankings?: PartyRankingItem[];
  truth_thresholds?: Array<{ min_score: number; tier: string; label: string; desc: string }>;
  last_ingestion_time?: string;
  last_poll_time?: string;
  benchmarks_summary?: InstitutionalBenchmark[];
}

export interface IngestionLog {
  id: number;
  source_name: string;
  source_url: string;
  articles_found: number;
  proposals_extracted: number;
  status: string;
  log_message?: string;
  timestamp: string;
}

export async function fetchStatsOverview(): Promise<StatsOverview> {
  const res = await fetch(`${API_BASE_URL}/api/stats/overview`, { cache: "no-store" });
  if (!res.ok) throw new Error("Errore nel recupero delle statistiche generali");
  return res.json();
}

export async function fetchComparisonMatrix(): Promise<ComparisonMatrixResponse> {
  const res = await fetch(`${API_BASE_URL}/api/comparison/matrix`, { cache: "no-store" });
  if (!res.ok) throw new Error("Errore nel recupero della matrice di comparazione");
  return res.json();
}

export async function fetchParties(): Promise<PoliticalParty[]> {
  const res = await fetch(`${API_BASE_URL}/api/parties`, { cache: "no-store" });
  if (!res.ok) throw new Error("Errore nel recupero dei partiti");
  return res.json();
}

export async function fetchPartyDetail(partyCodeOrId: string | number) {
  const res = await fetch(`${API_BASE_URL}/api/parties/${partyCodeOrId}`, { cache: "no-store" });
  if (!res.ok) throw new Error("Errore nel recupero del dossier del partito");
  return res.json();
}

export async function fetchProposals(params?: {
  party?: string;
  topic?: string;
  status?: string;
  action_type?: string;
  year?: number;
  search?: string;
  limit?: number;
}): Promise<PoliticalProposal[]> {
  const query = new URLSearchParams();
  if (params?.party) query.set("party", params.party);
  if (params?.topic) query.set("topic", params.topic);
  if (params?.status) query.set("status", params.status);
  if (params?.action_type) query.set("action_type", params.action_type);
  if (params?.year) query.set("year", params.year.toString());
  if (params?.search) query.set("search", params.search);
  if (params?.limit) query.set("limit", params.limit.toString());

  const res = await fetch(`${API_BASE_URL}/api/proposals?${query.toString()}`, { cache: "no-store" });
  if (!res.ok) throw new Error("Errore nel recupero delle proposte");
  return res.json();
}

export async function sendChatMessage(body: {
  question: string;
  mode?: string;
  filter_party?: string;
  filter_macro_argomento?: string;
}): Promise<ChatQueryResponse> {
  const res = await fetch(`${API_BASE_URL}/api/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error("Errore nella risposta del chatbot neutrale");
  return res.json();
}

export async function fetchMonitoredSources(): Promise<any[]> {
  const res = await fetch(`${API_BASE_URL}/api/ingestion/sources`, { cache: "no-store" });
  if (!res.ok) throw new Error("Errore nel recupero delle fonti");
  return res.json();
}

export async function fetchIngestionLogs(): Promise<IngestionLog[]> {
  const res = await fetch(`${API_BASE_URL}/api/ingestion/logs`, { cache: "no-store" });
  if (!res.ok) throw new Error("Errore nel recupero dei log di ingestion");
  return res.json();
}

export async function triggerFeedScan(): Promise<{ status: string; message: string }> {
  const res = await fetch(`${API_BASE_URL}/api/ingestion/trigger`, {
    method: "POST",
  });
  if (!res.ok) throw new Error("Errore nell'avvio della scansione");
  return res.json();
}

export async function submitManualIngest(data: {
  url?: string;
  raw_text?: string;
  title?: string;
}): Promise<PoliticalProposal[]> {
  const res = await fetch(`${API_BASE_URL}/api/ingestion/manual`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
  if (!res.ok) throw new Error("Errore nell'estrazione e ingestion manuale");
  return res.json();
}

export interface SchedulerStatus {
  is_active: boolean;
  interval_minutes: number;
  interval_seconds?: number;
  frequency: string;
  server_time?: string;
  next_run_time?: string;
}

export async function fetchBenchmarks(): Promise<InstitutionalBenchmark[]> {
  const res = await fetch(`${API_BASE_URL}/api/stats/benchmarks`, { cache: "no-store" });
  if (!res.ok) throw new Error("Errore nel recupero dei parametri istituzionali");
  return res.json();
}

export async function fetchSchedulerStatus(): Promise<SchedulerStatus> {
  const res = await fetch(`${API_BASE_URL}/api/ingestion/status`, { cache: "no-store" });
  if (!res.ok) throw new Error("Errore nel recupero dello stato dello scheduler");
  return res.json();
}

export interface InformationGap {
  party_name: string;
  party_code: string;
  topic: string;
  gap_score: number;
  existing_count: number;
  reason: string;
  queries: string[];
}

export async function fetchDetectedGaps(limit: number = 100, party?: string): Promise<InformationGap[]> {
  try {
    const url = party 
      ? `${API_BASE_URL}/api/ingestion/gaps?limit=${limit}&party=${encodeURIComponent(party)}`
      : `${API_BASE_URL}/api/ingestion/gaps?limit=${limit}`;
    const res = await fetch(url, { cache: "no-store" });
    if (!res.ok) return [];
    return res.json();
  } catch (e) {
    return [];
  }
}

export interface AuditLog {
  id: number;
  event_type: string;
  entity_type: string;
  entity_id?: string;
  entity_name: string;
  old_value?: string;
  new_value?: string;
  agent_responsible: string;
  details?: string;
  timestamp: string;
}

export interface AuditStats {
  total: number;
  aggiunta: number;
  modifica: number;
  cancellazione: number;
  sondaggi: number;
}

export interface AuditListResponse {
  total: number;
  logs: AuditLog[];
  event_types: string[];
  agents: string[];
  stats?: AuditStats;
}

export async function fetchAuditLogs(params?: {
  event_type?: string;
  agent?: string;
  search?: string;
  limit?: number;
  offset?: number;
}): Promise<AuditListResponse> {
  const query = new URLSearchParams();
  if (params?.event_type && params.event_type !== "Tutti") query.append("event_type", params.event_type);
  if (params?.agent && params.agent !== "Tutti") query.append("agent", params.agent);
  if (params?.search) query.append("search", params.search);
  if (params?.limit) query.append("limit", params.limit.toString());
  if (params?.offset) query.append("offset", params.offset.toString());

  const url = `${API_BASE_URL}/api/audit/logs${query.toString() ? `?${query.toString()}` : ""}`;
  const res = await fetch(url, { cache: "no-store" });
  if (!res.ok) throw new Error("Errore nel recupero del registro di audit");
  return res.json();
}

export async function triggerPollUpdate(): Promise<{ status: string; message: string; updated_parties: any[] }> {
  const res = await fetch(`${API_BASE_URL}/api/parties/update-polls`, {
    method: "POST",
    headers: { "Content-Type": "application/json" }
  });
  if (!res.ok) throw new Error("Errore nell'aggiornamento dei sondaggi elettorali");
  return res.json();
}

// -------------------------------------------------------------
// Dual Verification & Live Idea Analyzer API
// -------------------------------------------------------------

export async function reverifyProposal(proposalId: number): Promise<PoliticalProposal> {
  const res = await fetch(`${API_BASE_URL}/api/proposals/${proposalId}/reverify`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
  });
  if (!res.ok) throw new Error("Errore nella ri-verifica AI della proposta");
  return res.json();
}

export async function analyzeCustomIdea(payload: {
  idea_text: string;
  partito?: string;
  macro_argomento?: string;
  costo_stimato?: string;
  coperture_dichiarate?: string;
}): Promise<CustomIdeaAnalysisResponse> {
  const res = await fetch(`${API_BASE_URL}/api/proposals/analyze-idea`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Errore nell'analisi AI dell'idea politica");
  }
  return res.json();
}

// -------------------------------------------------------------
// Precision National Polls Observatory & AI Forecasts API
// -------------------------------------------------------------

export interface PollPartyConsensus {
  party_code: string;
  party_name: string;
  coalition: string;
  color: string;
  leader?: string | null;
  percentage: number;
  ci_low: number;
  ci_high: number;
  margin_of_error: number;
  previous_7d: number;
  delta_7d: number;
  trend_7d: string;
  previous_30d: number;
  delta_30d: number;
  trend_30d: string;
  observations_count: number;
  institutes_count: number;
  volatility: number;
  rosatellum_status: string;
}

export interface PollCoalitionSummary {
  name: string;
  color: string;
  party_codes: string[];
  percentage: number;
  ci_low: number;
  ci_high: number;
  margin_of_error: number;
  delta_30d: number;
  trend_30d: string;
}

export interface PollsSummaryResponse {
  generated_at: string;
  latest_poll_date: string;
  window_days: number;
  half_life_days: number;
  total_observations: number;
  live_web_observations: number;
  active_institutes_count: number;
  parties: PollPartyConsensus[];
  coalitions: PollCoalitionSummary[];
  house_effects: Record<string, Record<string, number>>;
  methodology: string;
}

export interface PollInstituteMatrixItem {
  code: string;
  name: string;
  commissioner?: string;
  methodology: string;
  reliability_grade: string;
  reliability_weight: number;
  sample_size: number;
  margin_of_error: number;
  official_website?: string;
  latest_poll_date: string;
  latest_source_url?: string;
  total_observations: number;
  live_observations: number;
  latest_values: Record<string, number>;
  house_effects: Record<string, number>;
}

export interface PollsInstitutesResponse {
  total_institutes: number;
  institutes: PollInstituteMatrixItem[];
  consensus_by_party: Record<string, number>;
}

export interface PollPartyForecast {
  party_code: string;
  party_name: string;
  coalition: string;
  color: string;
  current: number;
  weekly_velocity: number;
  volatility: number;
  momentum_label: string;
  rosatellum_status: string;
  forecast_30d: number;
  ci_30d_low: number;
  ci_30d_high: number;
  forecast_60d: number;
  ci_60d_low: number;
  ci_60d_high: number;
  forecast_90d: number;
  ci_90d_low: number;
  ci_90d_high: number;
}

export interface PollCoalitionForecast {
  name: string;
  color: string;
  current: number;
  forecast_30d: number;
  forecast_90d: number;
  delta_90d: number;
}

export interface PollsForecastsResponse {
  generated_at: string;
  model_name: string;
  parameters: Record<string, number>;
  ai_briefing: string;
  party_forecasts: PollPartyForecast[];
  coalition_forecasts: PollCoalitionForecast[];
  combined_timeline: Array<Record<string, any>>;
}

export interface PollObservationItem {
  id: number;
  institute_code: string;
  institute_name: string;
  commissioner?: string;
  party_code: string;
  party_name?: string;
  percentage: number;
  sample_size: number;
  margin_of_error: number;
  methodology: string;
  poll_date: string;
  source_url?: string;
  source_title?: string;
  is_verified_live: boolean;
}

export interface PollsObservationsResponse {
  total: number;
  observations: PollObservationItem[];
}

export async function fetchPollsSummary(windowDays: number = 60): Promise<PollsSummaryResponse> {
  const res = await fetch(`${API_BASE_URL}/api/polls/summary?window_days=${windowDays}`, { cache: "no-store" });
  if (!res.ok) throw new Error("Errore nel recupero del consenso sondaggi nazionali");
  return res.json();
}

export async function fetchPollsInstitutes(): Promise<PollsInstitutesResponse> {
  const res = await fetch(`${API_BASE_URL}/api/polls/institutes`, { cache: "no-store" });
  if (!res.ok) throw new Error("Errore nel recupero della matrice degli istituti demoscopici");
  return res.json();
}

export async function fetchPollsForecasts(daysHistory: number = 90): Promise<PollsForecastsResponse> {
  const res = await fetch(`${API_BASE_URL}/api/polls/forecasts?days_history=${daysHistory}`, { cache: "no-store" });
  if (!res.ok) throw new Error("Errore nel recupero delle stime e proiezioni AI dei sondaggi");
  return res.json();
}

export async function fetchPollsObservations(params?: {
  institute?: string;
  party?: string;
  only_live?: boolean;
  limit?: number;
}): Promise<PollsObservationsResponse> {
  const q = new URLSearchParams();
  if (params?.institute && params.institute !== "Tutti") q.set("institute", params.institute);
  if (params?.party && params.party !== "Tutti") q.set("party", params.party);
  if (params?.only_live) q.set("only_live", "true");
  if (params?.limit) q.set("limit", String(params.limit));
  const res = await fetch(`${API_BASE_URL}/api/polls/observations?${q.toString()}`, { cache: "no-store" });
  if (!res.ok) throw new Error("Errore nel recupero delle rilevazioni individuali");
  return res.json();
}

export async function syncNationalPolls(): Promise<{ status: string; message: string; updated_parties_count: number; summary: PollsSummaryResponse }> {
  const res = await fetch(`${API_BASE_URL}/api/polls/sync`, { method: "POST" });
  if (!res.ok) throw new Error("Errore nella sincronizzazione dei sondaggi nazionali");
  return res.json();
}

// -------------------------------------------------------------
// Admin & Visitor Telemetry (Accesso Esclusivo per Questo PC)
// -------------------------------------------------------------

export interface VisitorStatsResponse {
  online_now_count: number;
  today_visitors_count: number;
  total_visitors_count: number;
  total_page_views: number;
  device_breakdown: Record<string, number>;
  browser_breakdown: Record<string, number>;
  os_breakdown: Record<string, number>;
  top_paths: { path: string; count: number }[];
  server_time: string;
}

export interface VisitorIPItem {
  ip_address: string;
  first_seen: string | null;
  last_seen: string | null;
  is_online_now: boolean;
  total_visits: number;
  device_type: string;
  browser: string;
  os_name: string;
  country?: string | null;
  last_path: string;
  recent_paths: string[];
}

export interface VisitorListResponse {
  total_records: number;
  filter_applied: string;
  visitors: VisitorIPItem[];
}

export async function verifyAdminAccess(token?: string): Promise<{ authorized: boolean; is_localhost: boolean; client_ip: string }> {
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (token) headers["X-Admin-Token"] = token;
  const res = await fetch(`${API_BASE_URL}/api/admin/verify`, {
    method: "POST",
    headers,
    body: JSON.stringify({ secret_key: token || "" })
  });
  if (!res.ok) return { authorized: false, is_localhost: false, client_ip: "" };
  return res.json();
}

export async function loginAdmin(secretKey: string): Promise<{ success: boolean; token: string; message: string }> {
  const res = await fetch(`${API_BASE_URL}/api/admin/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ secret_key: secretKey })
  });
  if (!res.ok) throw new Error("Chiave di autorizzazione non corretta.");
  return res.json();
}

export async function fetchVisitorStats(token?: string): Promise<VisitorStatsResponse> {
  const headers: Record<string, string> = {};
  if (token) headers["X-Admin-Token"] = token;
  const res = await fetch(`${API_BASE_URL}/api/admin/visitors/stats`, {
    headers,
    cache: "no-store"
  });
  if (!res.ok) {
    if (res.status === 403) throw new Error("403_FORBIDDEN");
    throw new Error("Errore nel recupero delle metriche dei visitatori");
  }
  return res.json();
}

export async function fetchVisitorList(
  params?: { search?: string; filter_type?: string; limit?: number },
  token?: string
): Promise<VisitorListResponse> {
  const query = new URLSearchParams();
  if (params?.search) query.append("search", params.search);
  if (params?.filter_type) query.append("filter_type", params.filter_type);
  if (params?.limit) query.append("limit", params.limit.toString());

  const headers: Record<string, string> = {};
  if (token) headers["X-Admin-Token"] = token;

  const url = `${API_BASE_URL}/api/admin/visitors/list${query.toString() ? `?${query.toString()}` : ""}`;
  const res = await fetch(url, { headers, cache: "no-store" });
  if (!res.ok) {
    if (res.status === 403) throw new Error("403_FORBIDDEN");
    throw new Error("Errore nel recupero dell'elenco IP dei visitatori");
  }
  return res.json();
}

export async function clearVisitorLogs(token?: string): Promise<{ success: boolean; deleted_logs: number }> {
  const headers: Record<string, string> = {};
  if (token) headers["X-Admin-Token"] = token;
  const res = await fetch(`${API_BASE_URL}/api/admin/visitors/clear`, {
    method: "DELETE",
    headers
  });
  if (!res.ok) throw new Error("Errore nella cancellazione dei log visitatori");
  return res.json();
}




