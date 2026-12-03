"use client";

import React, { useEffect, useState } from "react";
import {
  ShieldCheck,
  Coins,
  Search,
  ExternalLink,
  Scale,
  Sparkles,
  FlaskConical,
  Send,
  CheckCircle2,
  AlertTriangle,
  XCircle,
  Landmark,
  Users,
  Briefcase,
  Globe,
  Cpu,
} from "lucide-react";
import {
  fetchProposals,
  fetchBenchmarks,
  analyzeCustomIdea,
  PoliticalProposal,
  InstitutionalBenchmark,
  CustomIdeaAnalysisResponse,
} from "@/lib/api";
import { ProposalCard } from "@/components/ProposalCard";
import { StatusBadge } from "@/components/StatusBadge";

const PRESET_IDEAS = [
  {
    label: "Flat Tax 15% per tutti",
    text: "Estensione della Flat Tax al 15% a tutti i contribuenti dipendenti e autonomi, che si ripaga da sola grazie all'emersione del sommerso.",
    cost: "Circa 45 miliardi € annui",
    cov: "Autofinanziamento da crescita economica e recupero evasione fiscale",
  },
  {
    label: "100% Rinnovabili entro il 2028",
    text: "Passaggio al 100% di energia da fonti rinnovabili in Italia entro il 2028 chiudendo tutte le centrali termoelettriche.",
    cost: "65 miliardi €",
    cov: "Fondi europei PNRR e investimenti privati",
  },
  {
    label: "Salario Minimo 9€ lordi",
    text: "Introduzione per legge del salario minimo a 9 euro lordi l'ora agganciato ai CCNL maggiormente rappresentativi con fondo transitorio per le PMI.",
    cost: "Circa 1,2 miliardi € per fondo transitorio PMI",
    cov: "Riordino tax expenditures e maggiore gettito contributivo da emersione",
  },
  {
    label: "Nucleare SMR di IV Gen",
    text: "Piano nazionale per il ritorno all'energia nucleare pulita con reattori modulari SMR di nuova generazione entro il 2035 per decarbonizzare l'industria.",
    cost: "Circa 12 miliardi € pluriennali in partenariato pubblico-privato",
    cov: "Capitali privati, garanzie SACE e fondi europei decarbonizzazione",
  },
];

export default function FactCheckPage() {
  const [proposals, setProposals] = useState<PoliticalProposal[]>([]);
  const [benchmarks, setBenchmarks] = useState<InstitutionalBenchmark[]>([]);
  const [loading, setLoading] = useState(true);

  // Filters
  const [statusFilter, setStatusFilter] = useState<string>("Tutti");
  const [searchQuery, setSearchQuery] = useState<string>("");

  // Live Dual Verification Analyzer State
  const [ideaText, setIdeaText] = useState("");
  const [ideaParty, setIdeaParty] = useState("");
  const [ideaCost, setIdeaCost] = useState("");
  const [ideaCov, setIdeaCov] = useState("");
  const [analyzing, setAnalyzing] = useState(false);
  const [analysisResult, setAnalysisResult] = useState<CustomIdeaAnalysisResponse | null>(null);
  const [analysisError, setAnalysisError] = useState<string | null>(null);

  useEffect(() => {
    async function loadData() {
      try {
        setLoading(true);
        const [propsData, benchData] = await Promise.all([
          fetchProposals({ limit: 500 }),
          fetchBenchmarks(),
        ]);
        setProposals(propsData);
        setBenchmarks(benchData);
      } catch (err) {
        console.error(err);
      } finally {
        setLoading(false);
      }
    }
    loadData();
  }, []);

  const handleAnalyzeIdea = async (e?: React.FormEvent, override?: { text: string; cost?: string; cov?: string }) => {
    if (e) e.preventDefault();
    const txt = (override?.text ?? ideaText).trim();
    if (txt.length < 15) {
      setAnalysisError("Inserisci almeno 15 caratteri per eseguire la Doppia Verifica AI.");
      return;
    }
    try {
      setAnalyzing(true);
      setAnalysisError(null);
      const res = await analyzeCustomIdea({
        idea_text: txt,
        partito: ideaParty.trim() || undefined,
        costo_stimato: (override?.cost ?? ideaCost).trim() || undefined,
        coperture_dichiarate: (override?.cov ?? ideaCov).trim() || undefined,
      });
      setAnalysisResult(res);
    } catch (err: any) {
      setAnalysisError(err.message || "Errore durante l'analisi AI.");
    } finally {
      setAnalyzing(false);
    }
  };

  const statuses = [
    "Tutti",
    "Verificato",
    "Parzialmente verificato",
    "Posizione programmatica",
    "In attesa di copertura",
    "Esagerato",
    "Inattuabile",
    "Fake / Infondato",
  ];

  const statusCounts: Record<string, number> = { Tutti: proposals.length };
  for (const p of proposals) {
    const key = (p.fact_check_status || "").trim().toLowerCase();
    statusCounts[key] = (statusCounts[key] || 0) + 1;
  }

  const filteredProposals = proposals.filter((p) => {
    if (statusFilter !== "Tutti") {
      if ((p.fact_check_status || "").trim().toLowerCase() !== statusFilter.toLowerCase()) {
        return false;
      }
    }
    if (searchQuery.trim()) {
      const q = searchQuery.toLowerCase();
      const matchSintesi = p.dichiarazione_sintesi.toLowerCase().includes(q);
      const matchParty = p.partito.toLowerCase().includes(q);
      const matchMotiv = p.fact_check_motivazione?.toLowerCase().includes(q) || false;
      const matchCost = p.costo_stimato?.toLowerCase().includes(q) || false;
      return matchSintesi || matchParty || matchMotiv || matchCost;
    }
    return true;
  });

  return (
    <div className="max-w-6xl mx-auto px-4 sm:px-6 py-6 sm:py-8 space-y-6">
      {/* Page Header */}
      <div className="border-b border-slate-200 dark:border-slate-800 pb-5">
        <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full text-xs font-semibold bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800 mb-2">
          <ShieldCheck className="w-3.5 h-3.5" />
          <span>Osservatorio Doppia Verifica AI • Coperture & Veridicità</span>
        </div>
        <h1 className="text-2xl sm:text-3xl font-black text-slate-900 dark:text-white tracking-tight">
          Doppia Verifica: Fattibilità Economica & Fondatezza delle Idee
        </h1>
        <p className="text-xs sm:text-sm text-slate-500 mt-1 max-w-3xl">
          Due verifiche indipendenti per ogni proposta: <strong>(1) Coperture economiche</strong> (da dove arrivano i soldi, impatto sul mondo reale, fattibilità realistica) e <strong>(2) Veridicità delle idee</strong> (quanto le ipotesi e teorie sottostanti corrispondono alla realtà empirica).
        </p>
      </div>

      {/* LIVE DUAL-VERIFICATION AI WORKBENCH */}
      <section className="bg-gradient-to-br from-white via-white to-blue-50/50 dark:from-slate-900 dark:via-slate-900 dark:to-blue-950/25 rounded-3xl border border-blue-200/80 dark:border-blue-900/60 p-5 sm:p-6 shadow-sm space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <div>
            <h2 className="text-sm sm:text-base font-black text-slate-900 dark:text-white flex items-center gap-2">
              <Sparkles className="w-4 h-4 text-blue-600 dark:text-blue-400" />
              <span>Analizzatore Live AI — Testa Qualsiasi Idea o Dichiarazione Politica</span>
            </h2>
            <p className="text-xs text-slate-500 mt-0.5">
              Inserisci una notizia, un'affermazione o una proposta: l'AI la rielabora come Dichiarazione Programmatica ed esegue entrambe le verifiche.
            </p>
          </div>
          <span className="inline-flex items-center gap-1.5 text-[10px] font-bold px-2.5 py-1 rounded-full bg-blue-100 text-blue-800 dark:bg-blue-950 dark:text-blue-300 self-start sm:self-auto">
            <Cpu className="w-3 h-3" />
            <span>Dual Verification Engine v2</span>
          </span>
        </div>

        {/* Preset test chips */}
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400 mr-1">Esempi rapidi:</span>
          {PRESET_IDEAS.map((preset) => (
            <button
              key={preset.label}
              type="button"
              disabled={analyzing}
              onClick={() => {
                setIdeaText(preset.text);
                setIdeaCost(preset.cost);
                setIdeaCov(preset.cov);
                handleAnalyzeIdea(undefined, { text: preset.text, cost: preset.cost, cov: preset.cov });
              }}
              className="px-2.5 py-1 rounded-full text-[11px] font-semibold bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-300 hover:border-blue-400 hover:text-blue-600 dark:hover:text-blue-400 transition-all"
            >
              {preset.label}
            </button>
          ))}
        </div>

        <form onSubmit={handleAnalyzeIdea} className="space-y-3">
          <textarea
            rows={2}
            value={ideaText}
            onChange={(e) => setIdeaText(e.target.value)}
            placeholder="Incolla una dichiarazione politica, una notizia o un'idea programmatica (es. 'Abolire la legge Fornero con Quota 41 per tutti finanziata con il recupero dell'evasione')..."
            className="w-full text-xs sm:text-sm bg-white dark:bg-slate-950/70 border border-slate-200 dark:border-slate-700 rounded-xl p-3 text-slate-900 dark:text-slate-100 focus:outline-hidden focus:ring-2 focus:ring-blue-500"
          />
          <div className="grid grid-cols-1 sm:grid-cols-4 gap-2.5">
            <input
              type="text"
              value={ideaParty}
              onChange={(e) => setIdeaParty(e.target.value)}
              placeholder="Partito (opzionale, auto-rilevato)"
              className="text-xs bg-white dark:bg-slate-950/70 border border-slate-200 dark:border-slate-700 rounded-xl px-3 py-2 text-slate-900 dark:text-slate-100"
            />
            <input
              type="text"
              value={ideaCost}
              onChange={(e) => setIdeaCost(e.target.value)}
              placeholder="Costo dichiarato (opzionale)"
              className="text-xs bg-white dark:bg-slate-950/70 border border-slate-200 dark:border-slate-700 rounded-xl px-3 py-2 text-slate-900 dark:text-slate-100"
            />
            <input
              type="text"
              value={ideaCov}
              onChange={(e) => setIdeaCov(e.target.value)}
              placeholder="Coperture dichiarate (opzionale)"
              className="text-xs bg-white dark:bg-slate-950/70 border border-slate-200 dark:border-slate-700 rounded-xl px-3 py-2 text-slate-900 dark:text-slate-100"
            />
            <button
              type="submit"
              disabled={analyzing || ideaText.trim().length < 15}
              className="inline-flex items-center justify-center gap-2 px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white text-xs font-bold shadow-xs transition-all"
            >
              <Send className="w-3.5 h-3.5" />
              <span>{analyzing ? "Verifica AI in corso..." : "Esegui Doppia Verifica AI"}</span>
            </button>
          </div>
        </form>

        {analysisError && (
          <div className="p-3 rounded-xl bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-800 text-xs text-rose-700 dark:text-rose-300">
            {analysisError}
          </div>
        )}

        {/* Live Analysis Output */}
        {analysisResult && (
          <div className="pt-4 border-t border-blue-200/60 dark:border-blue-900/50 space-y-4 animate-fadeIn">
            {/* Programmatic Reformulation */}
            <div className="p-4 rounded-2xl bg-white dark:bg-slate-900 border border-blue-200/70 dark:border-blue-800/60 space-y-1.5">
              <div className="flex flex-wrap items-center justify-between gap-2 text-[10px] font-bold uppercase tracking-wider text-blue-600 dark:text-blue-400">
                <span>Dichiarazione Programmatica Rielaborata ({analysisResult.partito} • {analysisResult.macro_argomento})</span>
                <span className="font-mono text-slate-400">Motore: {analysisResult.verified_by}</span>
              </div>
              <div className="text-sm font-black text-slate-900 dark:text-white">
                {analysisResult.programmatic_declaration.titolo_programmatico}
              </div>
              <p className="text-xs text-slate-600 dark:text-slate-300 leading-relaxed">
                {analysisResult.programmatic_declaration.dichiarazione_programmatica}
              </p>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              {/* Column 1: Economic Coverage & Real-World Impact */}
              <div className="p-4 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 space-y-3">
                <div className="flex items-center justify-between gap-2 pb-2 border-b border-slate-100 dark:border-slate-800">
                  <div className="flex items-center gap-1.5 text-xs font-black text-slate-900 dark:text-white">
                    <Coins className="w-4 h-4 text-emerald-600" />
                    <span>1. Coperture & Impatto sul Mondo Reale</span>
                  </div>
                  <span className="px-2 py-0.5 rounded-full text-[11px] font-bold bg-slate-100 dark:bg-slate-800 text-slate-800 dark:text-slate-200 font-mono">
                    {Math.round(analysisResult.economic_analysis.fattibilita_economica_score)}/100 • {analysisResult.economic_analysis.verdetto_fattibilita}
                  </span>
                </div>

                <div className="grid grid-cols-3 gap-2 text-center">
                  <div className="p-2 rounded-xl bg-slate-50 dark:bg-slate-800/60">
                    <div className="text-[9px] font-bold uppercase text-slate-400">Copertura</div>
                    <div className="text-sm font-black font-mono text-slate-900 dark:text-white">
                      {Math.round(analysisResult.economic_analysis.copertura_percentuale)}%
                    </div>
                  </div>
                  <div className="p-2 rounded-xl bg-slate-50 dark:bg-slate-800/60">
                    <div className="text-[9px] font-bold uppercase text-slate-400">% Manovra</div>
                    <div className="text-sm font-black font-mono text-slate-900 dark:text-white">
                      {analysisResult.economic_analysis.impatto_manovra_pct}%
                    </div>
                  </div>
                  <div className="p-2 rounded-xl bg-slate-50 dark:bg-slate-800/60">
                    <div className="text-[9px] font-bold uppercase text-slate-400">Deficit/PIL</div>
                    <div className="text-sm font-black font-mono text-slate-900 dark:text-white">
                      +{analysisResult.economic_analysis.impatto_deficit_pil_punti} pp
                    </div>
                  </div>
                </div>

                <div className="text-xs space-y-1">
                  <div className="font-bold text-slate-800 dark:text-slate-200">
                    Da dove arrivano i soldi ({analysisResult.economic_analysis.classificazione_copertura}):
                  </div>
                  <p className="text-slate-600 dark:text-slate-300 leading-relaxed">
                    {analysisResult.economic_analysis.da_dove_arrivano_i_soldi}
                  </p>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-[11px]">
                  <div className="p-2.5 rounded-xl bg-slate-50 dark:bg-slate-800/50 space-y-0.5">
                    <div className="font-bold text-slate-800 dark:text-slate-200 flex items-center gap-1"><Landmark className="w-3 h-3 text-indigo-500" /> Conti & Mercati</div>
                    <p className="text-slate-600 dark:text-slate-400 leading-snug">{analysisResult.economic_analysis.impatto_mondo_reale.conti_pubblici_mercati}</p>
                  </div>
                  <div className="p-2.5 rounded-xl bg-slate-50 dark:bg-slate-800/50 space-y-0.5">
                    <div className="font-bold text-slate-800 dark:text-slate-200 flex items-center gap-1"><Users className="w-3 h-3 text-emerald-500" /> Famiglie & Lavoro</div>
                    <p className="text-slate-600 dark:text-slate-400 leading-snug">{analysisResult.economic_analysis.impatto_mondo_reale.famiglie_lavoro}</p>
                  </div>
                  <div className="p-2.5 rounded-xl bg-slate-50 dark:bg-slate-800/50 space-y-0.5">
                    <div className="font-bold text-slate-800 dark:text-slate-200 flex items-center gap-1"><Briefcase className="w-3 h-3 text-amber-500" /> Imprese</div>
                    <p className="text-slate-600 dark:text-slate-400 leading-snug">{analysisResult.economic_analysis.impatto_mondo_reale.imprese_economia}</p>
                  </div>
                  <div className="p-2.5 rounded-xl bg-slate-50 dark:bg-slate-800/50 space-y-0.5">
                    <div className="font-bold text-slate-800 dark:text-slate-200 flex items-center gap-1"><Globe className="w-3 h-3 text-cyan-500" /> Società & Mondo</div>
                    <p className="text-slate-600 dark:text-slate-400 leading-snug">{analysisResult.economic_analysis.impatto_mondo_reale.servizi_societa_mondo}</p>
                  </div>
                </div>
              </div>

              {/* Column 2: Epistemic & Empirical Veracity */}
              <div className="p-4 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 space-y-3">
                <div className="flex items-center justify-between gap-2 pb-2 border-b border-slate-100 dark:border-slate-800">
                  <div className="flex items-center gap-1.5 text-xs font-black text-slate-900 dark:text-white">
                    <FlaskConical className="w-4 h-4 text-blue-600" />
                    <span>2. Veridicità delle Idee & Ipotesi Reali</span>
                  </div>
                  <StatusBadge status={analysisResult.veracity_analysis.status} score={analysisResult.veracity_analysis.truth_score} size="sm" />
                </div>

                <div className="text-xs font-semibold text-blue-700 dark:text-blue-300">
                  {analysisResult.veracity_analysis.fondatezza_teorica_label}
                </div>

                <div className="grid grid-cols-2 gap-2">
                  {[
                    { l: "Evidenza Empirica", v: analysisResult.veracity_analysis.dimensioni_epistemiche.evidenza_empirica },
                    { l: "Solidità Teorica", v: analysisResult.veracity_analysis.dimensioni_epistemiche.solidita_teoria },
                    { l: "Coerenza Giuridica", v: analysisResult.veracity_analysis.dimensioni_epistemiche.coerenza_giuridica },
                    { l: "Realismo Operativo", v: analysisResult.veracity_analysis.dimensioni_epistemiche.realismo_operativo },
                  ].map((d) => (
                    <div key={d.l} className="p-2 rounded-xl bg-slate-50 dark:bg-slate-800/60 space-y-1">
                      <div className="flex justify-between text-[10px]">
                        <span className="font-semibold text-slate-500">{d.l}</span>
                        <span className="font-mono font-bold text-slate-900 dark:text-white">{d.v}%</span>
                      </div>
                      <div className="h-1.5 rounded-full bg-slate-200 dark:bg-slate-700 overflow-hidden">
                        <div className={`h-full rounded-full ${d.v >= 75 ? "bg-emerald-500" : d.v >= 50 ? "bg-amber-500" : "bg-rose-500"}`} style={{ width: `${d.v}%` }} />
                      </div>
                    </div>
                  ))}
                </div>

                <div className="space-y-1.5">
                  {analysisResult.veracity_analysis.ipotesi_sottostanti.map((ass, i) => (
                    <div key={i} className="p-2.5 rounded-xl bg-slate-50 dark:bg-slate-800/50 text-[11px] space-y-1">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-bold text-slate-800 dark:text-slate-100">{ass.ipotesi}</span>
                        <span className={`px-1.5 py-0.5 rounded text-[9px] font-bold shrink-0 ${
                          ass.valutazione.toLowerCase().includes("smentita")
                            ? "bg-rose-100 text-rose-700 dark:bg-rose-950 dark:text-rose-300"
                            : ass.valutazione.toLowerCase().includes("confermata") && !ass.valutazione.toLowerCase().includes("parzialmente")
                            ? "bg-emerald-100 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300"
                            : "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300"
                        }`}>
                          {ass.valutazione}
                        </span>
                      </div>
                      <p className="text-slate-600 dark:text-slate-400 leading-snug">{ass.spiegazione}</p>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        )}
      </section>

      {/* Institutional Benchmarks Reference Table */}
      <section className="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 p-5 shadow-2xs space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 pb-3 border-b border-slate-100 dark:border-slate-800">
          <div>
            <h3 className="text-sm font-bold uppercase tracking-wider text-slate-900 dark:text-white flex items-center gap-2">
              <Scale className="w-4 h-4 text-blue-500" />
              <span>Parametri Istituzionali di Riferimento (ISTAT / MEF / Corte dei Conti)</span>
            </h3>
            <p className="text-xs text-slate-500 mt-0.5">
              Indicatori economici certificati usati come benchmark di confronto per ogni verifica.
            </p>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs border-collapse">
            <thead>
              <tr className="bg-slate-50 dark:bg-slate-800/60 text-slate-600 dark:text-slate-300 border-b border-slate-200 dark:border-slate-700">
                <th className="p-3 font-semibold">Categoria</th>
                <th className="p-3 font-semibold">Indicatore Ufficiale</th>
                <th className="p-3 font-semibold">Valore Ufficiale</th>
                <th className="p-3 font-semibold">Fonte Ufficiale del Dato</th>
                <th className="p-3 font-semibold">Rilevanza per le Promesse</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {benchmarks.map((b) => (
                <tr key={b.id} className="hover:bg-slate-50/50 dark:hover:bg-slate-800/30">
                  <td className="p-3 font-medium text-slate-700 dark:text-slate-300">{b.categoria}</td>
                  <td className="p-3 font-bold text-slate-900 dark:text-white">{b.indicatore}</td>
                  <td className="p-3 font-mono font-bold text-blue-600 dark:text-blue-400">
                    {b.valore} {b.unita}
                  </td>
                  <td className="p-3 text-slate-600 dark:text-slate-400">
                    <a
                      href={b.url_fonte || "#"}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 hover:underline text-indigo-600 dark:text-indigo-400"
                    >
                      <span>{b.fonte_istituzionale} ({b.anno_riferimento})</span>
                      <ExternalLink className="w-2.5 h-2.5" />
                    </a>
                  </td>
                  <td className="p-3 text-slate-500 dark:text-slate-400">{b.descrizione}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* Filter and Search Bar */}
      <div className="bg-white dark:bg-slate-900 p-4 rounded-xl border border-slate-200 dark:border-slate-800 shadow-xs flex flex-col sm:flex-row items-center justify-between gap-4">
        <div className="flex items-center gap-1.5 flex-wrap">
          {statuses.map((st) => {
            const isSelected = statusFilter === st;
            const cnt = st === "Tutti" ? proposals.length : statusCounts[st.toLowerCase()] || 0;
            return (
              <button
                key={st}
                onClick={() => setStatusFilter(st)}
                className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-all inline-flex items-center gap-1.5 ${
                  isSelected
                    ? "bg-slate-900 text-white dark:bg-white dark:text-slate-900 shadow-xs"
                    : "bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-400 hover:bg-slate-200 dark:hover:bg-slate-700"
                }`}
              >
                <span>{st}</span>
                <span className={`text-[10px] font-mono px-1.5 py-0.2 rounded-full ${isSelected ? "bg-white/20 dark:bg-slate-900/20" : "bg-slate-200/80 dark:bg-slate-700"}`}>
                  {cnt}
                </span>
              </button>
            );
          })}
        </div>

        <div className="relative w-full sm:w-72">
          <input
            type="text"
            placeholder="Cerca proposta o motivazione..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full text-xs bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg pl-8 pr-3 py-2 text-slate-900 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-emerald-500"
          />
          <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-2.5" />
        </div>
      </div>

      {/* Proposals Grid */}
      <div className="space-y-4">
        <div className="flex items-center justify-between text-xs text-slate-500">
          <span>Risultati trovati: {filteredProposals.length} (clicca su una scheda per aprire la Doppia Verifica completa)</span>
        </div>

        {loading ? (
          <div className="p-16 text-center text-slate-400">Caricamento delle verifiche di bilancio...</div>
        ) : filteredProposals.length === 0 ? (
          <div className="p-12 text-center bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 text-slate-500">
            Nessuna proposta corrispondente ai filtri selezionati.
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
            {filteredProposals.map((prop) => (
              <ProposalCard key={prop.id} proposal={prop} />
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
