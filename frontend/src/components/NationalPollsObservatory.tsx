"use client";

import React, { useEffect, useState, useMemo } from "react";
import Link from "next/link";
import {
  TrendingUp,
  RefreshCw,
  Building2,
  ListChecks,
  BarChart3,
  Sparkles,
  ExternalLink,
  CheckCircle2,
  ShieldCheck,
  Filter,
  Sliders,
} from "lucide-react";
import {
  ResponsiveContainer,
  LineChart,
  Line,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  Cell,
  LabelList,
  ReferenceLine,
} from "recharts";
import {
  fetchPollsSummary,
  fetchPollsInstitutes,
  fetchPollsForecasts,
  fetchPollsObservations,
  syncNationalPolls,
  PollsSummaryResponse,
  PollsInstitutesResponse,
  PollsForecastsResponse,
  PollObservationItem,
} from "@/lib/api";

const MAJOR_PARTY_CODES = ["FDI", "PD", "M5S", "FI", "FUTNAZ", "AVS", "LEGA", "AZ", "IV", "PIUEU"];

const PARTY_COLORS: Record<string, string> = {
  FDI: "#03386a",
  PD: "#ef3e36",
  M5S: "#f59e0b",
  FI: "#0087dc",
  FUTNAZ: "#1e293b",
  AVS: "#16a34a",
  LEGA: "#15803d",
  AZ: "#2563eb",
  IV: "#ec4899",
  PIUEU: "#f97316",
  CDX: "#2563eb",
  CAMPO_LARGO: "#dc2626",
};

interface NationalPollsObservatoryProps {
  onSynced?: () => void;
}

export function NationalPollsObservatory({ onSynced }: NationalPollsObservatoryProps) {
  const [subView, setSubView] = useState<"trends" | "institutes" | "registry" | "bars">("trends");
  const [summary, setSummary] = useState<PollsSummaryResponse | null>(null);
  const [institutesData, setInstitutesData] = useState<PollsInstitutesResponse | null>(null);
  const [forecasts, setForecasts] = useState<PollsForecastsResponse | null>(null);
  const [observations, setObservations] = useState<PollObservationItem[]>([]);
  const [obsTotal, setObsTotal] = useState<number>(0);

  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [syncMessage, setSyncMessage] = useState<string | null>(null);

  // Chart options
  const [chartMode, setChartMode] = useState<"parties" | "coalitions">("parties");
  const [selectedChartParties, setSelectedChartParties] = useState<string[]>(["FDI", "PD", "M5S", "FI", "FUTNAZ", "LEGA", "AVS"]);

  // Institute matrix mode
  const [showHouseEffects, setShowHouseEffects] = useState<boolean>(false);

  // Registry filters
  const [obsInstituteFilter, setObsInstituteFilter] = useState<string>("Tutti");
  const [obsPartyFilter, setObsPartyFilter] = useState<string>("Tutti");

  const loadAll = async () => {
    try {
      setLoading(true);
      const [sumRes, instRes, fcRes, obsRes] = await Promise.all([
        fetchPollsSummary(60),
        fetchPollsInstitutes(),
        fetchPollsForecasts(90),
        fetchPollsObservations({ limit: 120 }),
      ]);
      setSummary(sumRes);
      setInstitutesData(instRes);
      setForecasts(fcRes);
      setObservations(obsRes.observations);
      setObsTotal(obsRes.total);
    } catch (err) {
      console.error("[PollsObservatory] load error:", err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  useEffect(() => {
    if (subView !== "registry") return;
    fetchPollsObservations({
      institute: obsInstituteFilter,
      party: obsPartyFilter,
      limit: 120,
    })
      .then((res) => {
        setObservations(res.observations);
        setObsTotal(res.total);
      })
      .catch(() => {});
  }, [subView, obsInstituteFilter, obsPartyFilter]);

  const handleSync = async () => {
    try {
      setSyncing(true);
      setSyncMessage(null);
      const res = await syncNationalPolls();
      setSyncMessage(res.message);
      await loadAll();
      if (onSynced) onSynced();
    } catch (e: any) {
      setSyncMessage("Errore durante la sincronizzazione dei sondaggi live.");
    } finally {
      setSyncing(false);
    }
  };

  const toggleChartParty = (code: string) => {
    setSelectedChartParties((prev) =>
      prev.includes(code)
        ? prev.length > 1
          ? prev.filter((c) => c !== code)
          : prev
        : [...prev, code]
    );
  };

  // Find boundary label where historical ends and AI forecast begins
  const forecastBoundaryLabel = useMemo(() => {
    const tl = forecasts?.combined_timeline || [];
    const lastHist = [...tl].reverse().find((pt) => !pt.is_forecast);
    return lastHist?.label || null;
  }, [forecasts]);

  const partyColorMap = useMemo(() => {
    const m: Record<string, string> = { ...PARTY_COLORS };
    for (const p of summary?.parties || []) {
      if (p.color) m[p.party_code] = p.color;
    }
    return m;
  }, [summary]);

  if (loading && !summary) {
    return (
      <div className="bg-white dark:bg-slate-900 rounded-3xl border border-slate-200 dark:border-slate-800 p-8 text-center text-xs text-slate-400 animate-pulse">
        Caricamento Osservatorio Sondaggi Nazionali (12 istituti, House Effects & Proiezioni AI)...
      </div>
    );
  }

  const forecastMap = new Map((forecasts?.party_forecasts || []).map((f) => [f.party_code, f]));

  return (
    <div className="bg-white dark:bg-slate-900 rounded-3xl border border-slate-200/80 dark:border-slate-800 p-4 sm:p-6 shadow-2xs space-y-5">
      {/* Header & Sync Action */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 border-b border-slate-100 dark:border-slate-800 pb-4">
        <div>
          <div className="flex items-center gap-2 flex-wrap">
            <h2 className="text-base sm:text-lg font-black text-slate-900 dark:text-white flex items-center gap-2">
              <TrendingUp className="w-5 h-5 text-blue-600 dark:text-blue-400 shrink-0" />
              <span>Osservatorio Sondaggi Nazionali & Stime AI</span>
            </h2>
            <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 dark:bg-emerald-950/70 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800">
              {summary?.active_institutes_count || 12} Istituti • {summary?.total_observations || 0} Rilevazioni
            </span>
          </div>
          <p className="text-xs text-slate-500 mt-1 leading-relaxed">
            {summary?.methodology ||
              "Media ponderata Poll-of-Polls con decadimento temporale, pesatura campionaria, debiasing House Effects e proiezioni AI a 30/60/90 giorni."}
          </p>
        </div>

        <div className="flex items-center gap-2 shrink-0 flex-wrap">
          <button
            type="button"
            onClick={handleSync}
            disabled={syncing}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-bold bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white shadow-xs transition-all"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${syncing ? "animate-spin" : ""}`} />
            <span>{syncing ? "Sincronizzazione..." : "Sincronizza Sondaggi Live"}</span>
          </button>
        </div>
      </div>

      {syncMessage && (
        <div className="p-3 rounded-xl bg-blue-50 dark:bg-blue-950/50 border border-blue-200 dark:border-blue-800 text-xs text-blue-800 dark:text-blue-300 flex items-center justify-between gap-2">
          <span className="flex items-center gap-1.5">
            <CheckCircle2 className="w-4 h-4 shrink-0 text-blue-600" />
            <span>{syncMessage}</span>
          </span>
          <Link href="/audit" className="font-bold underline shrink-0">
            Registro Audit
          </Link>
        </div>
      )}

      {/* AI Executive Briefing Banner */}
      {forecasts?.ai_briefing && (
        <div className="p-4 rounded-2xl bg-gradient-to-r from-blue-50/80 via-indigo-50/60 to-emerald-50/60 dark:from-blue-950/35 dark:via-indigo-950/25 dark:to-emerald-950/25 border border-blue-200/70 dark:border-blue-800/60 space-y-1.5">
          <div className="flex items-center justify-between gap-2 flex-wrap">
            <div className="text-[11px] font-black uppercase tracking-wider text-blue-700 dark:text-blue-300 flex items-center gap-1.5">
              <Sparkles className="w-3.5 h-3.5" />
              <span>Briefing Econometrico & Stime AI ({forecasts.model_name})</span>
            </div>
            <span className="text-[10px] font-mono text-slate-500">
              Ultima rilevazione: <strong>{summary?.latest_poll_date}</strong>
            </span>
          </div>
          <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">{forecasts.ai_briefing}</p>
        </div>
      )}

      {/* Coalition Consensus & 90d AI Forecast Cards */}
      {summary?.coalitions && (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          {summary.coalitions.slice(0, 4).map((coal) => {
            const cf = forecasts?.coalition_forecasts.find((x) => x.name === coal.name);
            return (
              <div
                key={coal.name}
                className="p-3.5 rounded-2xl bg-slate-50/80 dark:bg-slate-800/40 border border-slate-200/80 dark:border-slate-800 space-y-1.5"
              >
                <div className="flex items-center gap-2">
                  <span className="w-2.5 h-2.5 rounded-full shrink-0" style={{ backgroundColor: coal.color }} />
                  <span className="text-xs font-bold text-slate-800 dark:text-slate-100 truncate">{coal.name}</span>
                </div>
                <div className="flex items-baseline justify-between">
                  <span className="text-2xl font-black font-mono text-slate-950 dark:text-white">{coal.percentage}%</span>
                  <span className="text-[10px] font-mono text-slate-500">
                    IC 95%: {coal.ci_low}–{coal.ci_high}%
                  </span>
                </div>
                <div className="flex items-center justify-between text-[11px] pt-1 border-t border-slate-200/60 dark:border-slate-700/60">
                  <span className="text-slate-500">
                    Var. 30g:{" "}
                    <strong
                      className={
                        coal.delta_30d > 0
                          ? "text-emerald-600 dark:text-emerald-400"
                          : coal.delta_30d < 0
                          ? "text-rose-600 dark:text-rose-400"
                          : "text-slate-600 dark:text-slate-300"
                      }
                    >
                      {coal.trend_30d}
                    </strong>
                  </span>
                  {cf && (
                    <span className="font-mono font-bold text-blue-600 dark:text-blue-400">
                      AI +90g: {cf.forecast_90d}%
                    </span>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Sub-view Switcher */}
      <div className="flex flex-wrap items-center gap-1.5 bg-slate-100 dark:bg-slate-800/80 p-1.5 rounded-2xl">
        {[
          { id: "trends" as const, label: "Trend & Stime AI (+90g)", icon: <TrendingUp className="w-3.5 h-3.5" /> },
          { id: "institutes" as const, label: `Matrice ${institutesData?.total_institutes || 12} Istituti & House Effects`, icon: <Building2 className="w-3.5 h-3.5" /> },
          { id: "registry" as const, label: `Registro Rilevazioni (${obsTotal})`, icon: <ListChecks className="w-3.5 h-3.5" /> },
          { id: "bars" as const, label: "Barre Tutti i 22 Partiti", icon: <BarChart3 className="w-3.5 h-3.5" /> },
        ].map((tab) => (
          <button
            key={tab.id}
            type="button"
            onClick={() => setSubView(tab.id)}
            className={`inline-flex items-center gap-1.5 px-3 py-2 rounded-xl text-xs font-bold transition-all ${
              subView === tab.id
                ? "bg-white dark:bg-slate-900 text-blue-600 dark:text-blue-400 shadow-xs"
                : "text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white"
            }`}
          >
            {tab.icon}
            <span>{tab.label}</span>
          </button>
        ))}
      </div>

      {/* ================================================================= */}
      {/* VIEW 1: HISTORICAL TREND + AI FORECASTS (+30 / +60 / +90 DAYS)    */}
      {/* ================================================================= */}
      {subView === "trends" && forecasts && (
        <div className="space-y-5">
          {/* Chart Controls */}
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2.5">
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={() => setChartMode("parties")}
                className={`px-3 py-1 rounded-lg text-xs font-bold border ${
                  chartMode === "parties"
                    ? "bg-slate-900 text-white dark:bg-white dark:text-slate-900 border-transparent"
                    : "bg-slate-50 dark:bg-slate-800 text-slate-600 dark:text-slate-300 border-slate-200 dark:border-slate-700"
                }`}
              >
                Andamento Partiti
              </button>
              <button
                type="button"
                onClick={() => setChartMode("coalitions")}
                className={`px-3 py-1 rounded-lg text-xs font-bold border ${
                  chartMode === "coalitions"
                    ? "bg-slate-900 text-white dark:bg-white dark:text-slate-900 border-transparent"
                    : "bg-slate-50 dark:bg-slate-800 text-slate-600 dark:text-slate-300 border-slate-200 dark:border-slate-700"
                }`}
              >
                Sfida CDX vs Campo Largo
              </button>
            </div>

            {chartMode === "parties" && (
              <div className="flex flex-wrap items-center gap-1">
                {MAJOR_PARTY_CODES.map((code) => {
                  const active = selectedChartParties.includes(code);
                  return (
                    <button
                      key={code}
                      type="button"
                      onClick={() => toggleChartParty(code)}
                      className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-bold border transition-all ${
                        active
                          ? "bg-white dark:bg-slate-800 text-slate-900 dark:text-white border-slate-300 dark:border-slate-600 shadow-2xs"
                          : "bg-slate-100/60 dark:bg-slate-900 text-slate-400 border-transparent opacity-60"
                      }`}
                    >
                      <span className="w-2 h-2 rounded-full" style={{ backgroundColor: partyColorMap[code] }} />
                      <span>{code}</span>
                    </button>
                  );
                })}
              </div>
            )}
          </div>

          {/* Multi-Line Historical + Forecast Chart */}
          <div className="h-80 w-full bg-slate-50/60 dark:bg-slate-950/40 rounded-2xl border border-slate-200/70 dark:border-slate-800 p-3">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={forecasts.combined_timeline} margin={{ top: 15, right: 20, left: -12, bottom: 5 }}>
                <CartesianGrid strokeDasharray="3 3" opacity={0.18} />
                <XAxis dataKey="label" tick={{ fontSize: 10, fill: "#64748b" }} />
                <YAxis unit="%" tick={{ fontSize: 10, fill: "#64748b" }} domain={chartMode === "coalitions" ? [30, 52] : [0, "auto"]} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "rgba(15, 23, 42, 0.95)",
                    borderColor: "#334155",
                    borderRadius: "14px",
                    fontSize: "11px",
                    color: "#fff",
                  }}
                  formatter={(value: any, name: any) => [`${value}%`, name === "CDX" ? "Centrodestra (CDX)" : name === "CAMPO_LARGO" ? "Campo Largo (CSX+M5S)" : name]}
                />
                {forecastBoundaryLabel && (
                  <ReferenceLine
                    x={forecastBoundaryLabel}
                    stroke="#6366f1"
                    strokeDasharray="4 4"
                    label={{ value: "Oggi → Stime AI", position: "insideTopRight", fill: "#6366f1", fontSize: 10, fontWeight: 700 }}
                  />
                )}
                {chartMode === "coalitions" ? (
                  <>
                    <Line type="monotone" dataKey="CDX" name="CDX" stroke="#2563eb" strokeWidth={3} dot={{ r: 3 }} />
                    <Line type="monotone" dataKey="CAMPO_LARGO" name="CAMPO_LARGO" stroke="#dc2626" strokeWidth={3} dot={{ r: 3 }} />
                  </>
                ) : (
                  selectedChartParties.map((code) => (
                    <Line
                      key={code}
                      type="monotone"
                      dataKey={code}
                      name={code}
                      stroke={partyColorMap[code] || "#3b82f6"}
                      strokeWidth={2.5}
                      dot={{ r: 2.5 }}
                    />
                  ))
                )}
              </LineChart>
            </ResponsiveContainer>
          </div>

          {/* Complete 22-Party Consensus + AI 30/60/90d Forecast + Rosatellum 3% Table */}
          <div className="overflow-x-auto rounded-2xl border border-slate-200 dark:border-slate-800">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="bg-slate-50 dark:bg-slate-800/70 text-slate-600 dark:text-slate-300 border-b border-slate-200 dark:border-slate-700 text-[11px]">
                  <th className="p-3 font-bold">Partito</th>
                  <th className="p-3 font-bold text-center">Media AI</th>
                  <th className="p-3 font-bold text-center">IC 95%</th>
                  <th className="p-3 font-bold text-center">Var. 30g</th>
                  <th className="p-3 font-bold text-center">Stima +30g</th>
                  <th className="p-3 font-bold text-center">Stima +90g (IC)</th>
                  <th className="p-3 font-bold">Andamento AI</th>
                  <th className="p-3 font-bold">Soglia 3%</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {(summary?.parties || []).map((p) => {
                  const fc = forecastMap.get(p.party_code);
                  return (
                    <tr key={p.party_code} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/30">
                      <td className="p-3">
                        <Link href={`/parties?code=${p.party_code}`} className="flex items-center gap-2 group">
                          <span className="w-2.5 h-2.5 rounded-full shrink-0" style={{ backgroundColor: p.color }} />
                          <span className="font-bold text-slate-900 dark:text-white group-hover:text-blue-600">
                            {p.party_name}
                          </span>
                          <span className="text-[10px] font-mono text-slate-400">({p.party_code})</span>
                        </Link>
                      </td>
                      <td className="p-3 text-center font-mono font-black text-slate-950 dark:text-white">
                        {p.percentage}%
                      </td>
                      <td className="p-3 text-center font-mono text-[11px] text-slate-500">
                        {p.ci_low}–{p.ci_high}%
                      </td>
                      <td className="p-3 text-center">
                        <span
                          className={`font-mono font-bold text-[11px] px-1.5 py-0.5 rounded ${
                            p.delta_30d > 0
                              ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/70 dark:text-emerald-300"
                              : p.delta_30d < 0
                              ? "bg-rose-50 text-rose-700 dark:bg-rose-950/70 dark:text-rose-300"
                              : "bg-slate-100 text-slate-500 dark:bg-slate-800 dark:text-slate-400"
                          }`}
                        >
                          {p.trend_30d}
                        </span>
                      </td>
                      <td className="p-3 text-center font-mono font-semibold text-slate-700 dark:text-slate-300">
                        {fc ? `${fc.forecast_30d}%` : "-"}
                      </td>
                      <td className="p-3 text-center font-mono">
                        {fc ? (
                          <div>
                            <span className="font-black text-blue-600 dark:text-blue-400">{fc.forecast_90d}%</span>
                            <span className="text-[10px] text-slate-400 block">
                              ({fc.ci_90d_low}–{fc.ci_90d_high}%)
                            </span>
                          </div>
                        ) : (
                          "-"
                        )}
                      </td>
                      <td className="p-3">
                        <span
                          className={`inline-block text-[10px] font-bold px-2 py-0.5 rounded-full ${
                            fc?.momentum_label.includes("crescita")
                              ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300"
                              : fc?.momentum_label.includes("calo") || fc?.momentum_label.includes("flessione")
                              ? "bg-rose-50 text-rose-700 dark:bg-rose-950/60 dark:text-rose-300"
                              : "bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-400"
                          }`}
                        >
                          {fc?.momentum_label || "Stabile"}
                        </span>
                      </td>
                      <td className="p-3 text-[11px] font-medium text-slate-600 dark:text-slate-400">
                        <span
                          className={`px-2 py-0.5 rounded text-[10px] font-semibold ${
                            p.rosatellum_status.includes("sicuro") || p.rosatellum_status.includes("Sopra")
                              ? "bg-emerald-50/70 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-300"
                              : p.rosatellum_status.includes("bilico")
                              ? "bg-amber-50 text-amber-800 dark:bg-amber-950/50 dark:text-amber-300"
                              : "bg-slate-100 text-slate-500 dark:bg-slate-800 dark:text-slate-400"
                          }`}
                        >
                          {p.rosatellum_status}
                        </span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* ================================================================= */}
      {/* VIEW 2: 12 NATIONAL POLLING INSTITUTES MATRIX & HOUSE EFFECTS     */}
      {/* ================================================================= */}
      {subView === "institutes" && institutesData && (
        <div className="space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
            <p className="text-xs text-slate-500">
              Confronto diretto fra tutti i <strong>{institutesData.total_institutes} istituti demoscopici italiani</strong> registrati AGCOM. Gli <em>House Effects</em> misurano lo scostamento sistematico storico di ciascun istituto rispetto alla media nazionale.
            </p>
            <button
              type="button"
              onClick={() => setShowHouseEffects((v) => !v)}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-bold border shrink-0 transition-all ${
                showHouseEffects
                  ? "bg-indigo-600 text-white border-indigo-600"
                  : "bg-slate-50 dark:bg-slate-800 text-slate-700 dark:text-slate-300 border-slate-200 dark:border-slate-700"
              }`}
            >
              <Sliders className="w-3.5 h-3.5" />
              <span>{showHouseEffects ? "Vista: House Effects AI (pp)" : "Mostra House Effects AI"}</span>
            </button>
          </div>

          <div className="overflow-x-auto rounded-2xl border border-slate-200 dark:border-slate-800">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="bg-slate-50 dark:bg-slate-800/70 text-slate-600 dark:text-slate-300 border-b border-slate-200 dark:border-slate-700 text-[11px]">
                  <th className="p-3 font-bold">Istituto (Committente)</th>
                  <th className="p-3 font-bold text-center">Grado</th>
                  <th className="p-3 font-bold text-center">Campione</th>
                  <th className="p-3 font-bold text-center">Data</th>
                  {["FDI", "PD", "M5S", "FI", "FUTNAZ", "AVS", "LEGA", "AZ", "IV"].map((c) => (
                    <th key={c} className="p-2.5 font-bold text-center font-mono">
                      {c}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {/* Consensus reference row */}
                <tr className="bg-blue-50/70 dark:bg-blue-950/35 font-bold">
                  <td className="p-3 text-blue-900 dark:text-blue-200">Media Ponderata Poll-of-Polls AI</td>
                  <td className="p-3 text-center font-mono text-blue-700 dark:text-blue-300">AI</td>
                  <td className="p-3 text-center font-mono text-[11px] text-blue-700 dark:text-blue-300">Aggregato</td>
                  <td className="p-3 text-center font-mono text-[11px]">{summary?.latest_poll_date}</td>
                  {["FDI", "PD", "M5S", "FI", "FUTNAZ", "AVS", "LEGA", "AZ", "IV"].map((c) => (
                    <td key={c} className="p-2.5 text-center font-mono font-black text-blue-900 dark:text-blue-100">
                      {showHouseEffects ? "0.00" : `${institutesData.consensus_by_party[c] ?? "-"}%`}
                    </td>
                  ))}
                </tr>

                {institutesData.institutes.map((inst) => (
                  <tr key={inst.code} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/30">
                    <td className="p-3">
                      <a
                        href={inst.official_website || "#"}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="font-bold text-slate-900 dark:text-white hover:text-blue-600 inline-flex items-center gap-1"
                      >
                        <span>{inst.name}</span>
                        <ExternalLink className="w-2.5 h-2.5 opacity-50" />
                      </a>
                      <div className="text-[10px] text-slate-400">
                        {inst.commissioner} • {inst.methodology}
                      </div>
                    </td>
                    <td className="p-3 text-center">
                      <span className="px-2 py-0.5 rounded font-mono font-bold text-[10px] bg-emerald-50 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800">
                        {inst.reliability_grade}
                      </span>
                    </td>
                    <td className="p-3 text-center font-mono text-[11px] text-slate-500">
                      N={inst.sample_size}
                      <span className="block text-[9px]">±{inst.margin_of_error}%</span>
                    </td>
                    <td className="p-3 text-center font-mono text-[11px] text-slate-500">{inst.latest_poll_date}</td>
                    {["FDI", "PD", "M5S", "FI", "FUTNAZ", "AVS", "LEGA", "AZ", "IV"].map((c) => {
                      if (showHouseEffects) {
                        const he = inst.house_effects[c] ?? 0;
                        return (
                          <td key={c} className="p-2.5 text-center font-mono text-[11px]">
                            <span
                              className={`px-1.5 py-0.5 rounded font-bold ${
                                he > 0.08
                                  ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300"
                                  : he < -0.08
                                  ? "bg-rose-50 text-rose-700 dark:bg-rose-950/60 dark:text-rose-300"
                                  : "text-slate-400"
                              }`}
                            >
                              {he >= 0 ? `+${he.toFixed(2)}` : he.toFixed(2)}
                            </span>
                          </td>
                        );
                      }
                      const val = inst.latest_values[c];
                      return (
                        <td key={c} className="p-2.5 text-center font-mono font-semibold text-slate-800 dark:text-slate-200">
                          {val !== undefined ? `${val}%` : "-"}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* ================================================================= */}
      {/* VIEW 3: FULL TRACEABLE INDIVIDUAL POLL OBSERVATIONS REGISTRY      */}
      {/* ================================================================= */}
      {subView === "registry" && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 flex-wrap">
              <Filter className="w-3.5 h-3.5 text-slate-400" />
              <select
                value={obsInstituteFilter}
                onChange={(e) => setObsInstituteFilter(e.target.value)}
                className="text-xs bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-xl px-3 py-1.5 font-semibold text-slate-800 dark:text-slate-200"
              >
                <option value="Tutti">Tutti gli Istituti ({institutesData?.total_institutes || 12})</option>
                {(institutesData?.institutes || []).map((i) => (
                  <option key={i.code} value={i.code}>
                    {i.name} ({i.commissioner})
                  </option>
                ))}
              </select>

              <select
                value={obsPartyFilter}
                onChange={(e) => setObsPartyFilter(e.target.value)}
                className="text-xs bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-xl px-3 py-1.5 font-semibold text-slate-800 dark:text-slate-200"
              >
                <option value="Tutti">Tutti i Partiti (22)</option>
                {(summary?.parties || []).map((p) => (
                  <option key={p.party_code} value={p.party_code}>
                    {p.party_name} ({p.party_code})
                  </option>
                ))}
              </select>
            </div>
            <span className="text-xs text-slate-500 font-mono">
              Mostrate {observations.length} di {obsTotal} rilevazioni tracciate
            </span>
          </div>

          <div className="overflow-x-auto rounded-2xl border border-slate-200 dark:border-slate-800 max-h-[460px] overflow-y-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead className="sticky top-0 z-10">
                <tr className="bg-slate-50 dark:bg-slate-800 text-slate-600 dark:text-slate-300 border-b border-slate-200 dark:border-slate-700 text-[11px]">
                  <th className="p-3 font-bold">Data</th>
                  <th className="p-3 font-bold">Istituto & Committente</th>
                  <th className="p-3 font-bold">Partito</th>
                  <th className="p-3 font-bold text-center">Dato (%)</th>
                  <th className="p-3 font-bold text-center">Campione / ME</th>
                  <th className="p-3 font-bold">Origine & Fonte</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {observations.map((ob) => (
                  <tr key={ob.id} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/30">
                    <td className="p-3 font-mono text-[11px] text-slate-500 whitespace-nowrap">{ob.poll_date}</td>
                    <td className="p-3">
                      <span className="font-bold text-slate-900 dark:text-white">{ob.institute_name}</span>
                      <span className="block text-[10px] text-slate-400">
                        {ob.commissioner} • {ob.methodology}
                      </span>
                    </td>
                    <td className="p-3 font-semibold text-slate-800 dark:text-slate-200">
                      {ob.party_name || ob.party_code}{" "}
                      <span className="text-[10px] font-mono text-slate-400">({ob.party_code})</span>
                    </td>
                    <td className="p-3 text-center font-mono font-black text-slate-950 dark:text-white">
                      {ob.percentage}%
                    </td>
                    <td className="p-3 text-center font-mono text-[11px] text-slate-500">
                      N={ob.sample_size} (±{ob.margin_of_error}%)
                    </td>
                    <td className="p-3">
                      <div className="flex items-center gap-1.5">
                        {ob.is_verified_live && (
                          <span className="px-1.5 py-0.5 rounded text-[9px] font-bold bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300">
                            LIVE WEB
                          </span>
                        )}
                        {ob.source_url ? (
                          <a
                            href={ob.source_url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="text-blue-600 dark:text-blue-400 hover:underline inline-flex items-center gap-1 text-[11px] truncate max-w-[220px]"
                          >
                            <span className="truncate">{ob.source_title || "Fonte Ufficiale"}</span>
                            <ExternalLink className="w-3 h-3 shrink-0" />
                          </a>
                        ) : (
                          <span className="text-slate-400 text-[11px]">Archivio Demoscopico</span>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* ================================================================= */}
      {/* VIEW 4: FULL 22-PARTY VERTICAL BAR CHART WITH 95% CI              */}
      {/* ================================================================= */}
      {subView === "bars" && summary && (
        <div className="overflow-x-auto pb-2 rounded-xl">
          <div className="min-w-[1150px] h-80 pt-2">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={summary.parties} margin={{ top: 25, right: 15, left: -10, bottom: 42 }}>
                <CartesianGrid strokeDasharray="3 3" opacity={0.15} vertical={false} />
                <XAxis dataKey="party_code" interval={0} angle={-18} textAnchor="end" tick={{ fontSize: 11, fontWeight: 700, fill: "#64748b" }} />
                <YAxis tick={{ fontSize: 10, fill: "#64748b" }} unit="%" domain={[0, "dataMax + 4"]} />
                <Tooltip
                  content={({ active, payload }) => {
                    if (active && payload && payload.length) {
                      const d = payload[0].payload;
                      const fc = forecastMap.get(d.party_code);
                      return (
                        <div className="p-3 bg-slate-900/95 text-white rounded-2xl shadow-xl text-xs space-y-1.5 border border-slate-700 min-w-[200px]">
                          <div className="font-bold flex items-center gap-2">
                            <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: d.color }} />
                            <span>{d.party_name}</span>
                          </div>
                          <div className="flex justify-between">
                            <span className="text-slate-400">Poll-of-Polls AI:</span>
                            <span className="font-black font-mono">{d.percentage}%</span>
                          </div>
                          <div className="flex justify-between text-[11px]">
                            <span className="text-slate-400">IC 95%:</span>
                            <span className="font-mono">{d.ci_low}–{d.ci_high}%</span>
                          </div>
                          <div className="flex justify-between text-[11px]">
                            <span className="text-slate-400">Var. 30g:</span>
                            <span className="font-mono font-bold">{d.trend_30d}</span>
                          </div>
                          {fc && (
                            <div className="flex justify-between text-[11px] text-blue-300 pt-1 border-t border-slate-800">
                              <span>Stima AI +90g:</span>
                              <span className="font-mono font-bold">{fc.forecast_90d}%</span>
                            </div>
                          )}
                        </div>
                      );
                    }
                    return null;
                  }}
                />
                <Bar dataKey="percentage" radius={[8, 8, 0, 0]}>
                  {summary.parties.map((entry, idx) => (
                    <Cell key={`bar-${idx}`} fill={entry.color || "#3b82f6"} />
                  ))}
                  <LabelList dataKey="percentage" position="top" offset={6} formatter={(v: any) => `${v}%`} className="text-[11px] font-bold fill-slate-700 dark:fill-slate-200" />
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}
    </div>
  );
}
