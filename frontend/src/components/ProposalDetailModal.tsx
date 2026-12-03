"use client";

import React, { useEffect, useState } from "react";
import {
  X,
  ExternalLink,
  Calendar,
  Coins,
  ShieldCheck,
  Scale,
  CheckCircle2,
  AlertTriangle,
  Globe2,
  Info,
  Sparkles,
  RefreshCw,
  Landmark,
  Users,
  Briefcase,
  Globe,
  FlaskConical,
  XCircle,
  HelpCircle,
  FileText,
} from "lucide-react";
import { PoliticalProposal, ProgrammaticStatement, reverifyProposal } from "@/lib/api";
import { formatItalianLongDate } from "@/lib/dateUtils";
import { StatusBadge } from "./StatusBadge";
import { TopicBadge } from "./TopicBadge";

interface ProposalDetailModalProps {
  proposal: PoliticalProposal | null;
  isOpen: boolean;
  onClose: () => void;
}

function getAssumptionBadge(valutazione: string) {
  const v = (valutazione || "").toLowerCase();
  if (v.includes("smentita") || v.includes("irrealistica")) {
    return {
      cls: "bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-950/60 dark:text-rose-300 dark:border-rose-800",
      icon: <XCircle className="w-3 h-3 shrink-0" />,
    };
  }
  if (v.includes("controversa") || v.includes("dibattuta")) {
    return {
      cls: "bg-amber-50 text-amber-800 border-amber-200 dark:bg-amber-950/60 dark:text-amber-300 dark:border-amber-800",
      icon: <AlertTriangle className="w-3 h-3 shrink-0" />,
    };
  }
  if (v.includes("parzialmente")) {
    return {
      cls: "bg-blue-50 text-blue-700 border-blue-200 dark:bg-blue-950/60 dark:text-blue-300 dark:border-blue-800",
      icon: <HelpCircle className="w-3 h-3 shrink-0" />,
    };
  }
  return {
    cls: "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-950/60 dark:text-emerald-300 dark:border-emerald-800",
    icon: <CheckCircle2 className="w-3 h-3 shrink-0" />,
  };
}

function getFeasibilityTheme(score: number) {
  if (score >= 75) {
    return {
      bg: "bg-emerald-50/80 dark:bg-emerald-950/30 border-emerald-200 dark:border-emerald-800/70",
      text: "text-emerald-800 dark:text-emerald-300",
      bar: "bg-emerald-500",
    };
  }
  if (score >= 55) {
    return {
      bg: "bg-blue-50/80 dark:bg-blue-950/30 border-blue-200 dark:border-blue-800/70",
      text: "text-blue-800 dark:text-blue-300",
      bar: "bg-blue-500",
    };
  }
  if (score >= 30) {
    return {
      bg: "bg-amber-50/80 dark:bg-amber-950/30 border-amber-200 dark:border-amber-800/70",
      text: "text-amber-900 dark:text-amber-300",
      bar: "bg-amber-500",
    };
  }
  return {
    bg: "bg-rose-50/80 dark:bg-rose-950/30 border-rose-200 dark:border-rose-800/70",
    text: "text-rose-800 dark:text-rose-300",
    bar: "bg-rose-500",
  };
}

export function ProposalDetailModal({ proposal, isOpen, onClose }: ProposalDetailModalProps) {
  const [liveProposal, setLiveProposal] = useState<PoliticalProposal | null>(proposal);
  const [reverifying, setReverifying] = useState(false);
  const [reverifyMsg, setReverifyMsg] = useState<string | null>(null);

  useEffect(() => {
    setLiveProposal(proposal);
    setReverifyMsg(null);
  }, [proposal]);

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    if (isOpen) {
      document.body.style.overflow = "hidden";
      window.addEventListener("keydown", handleKeyDown);
    } else {
      document.body.style.overflow = "unset";
    }
    return () => {
      document.body.style.overflow = "unset";
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, [isOpen, onClose]);

  if (!isOpen || !liveProposal) return null;

  const p = liveProposal;
  const partyColor = p.party_color || "#3b82f6";
  const formattedDate = formatItalianLongDate(p.timestamp);

  const progObj: ProgrammaticStatement | null =
    p.programmatic_statement && typeof p.programmatic_statement === "object"
      ? p.programmatic_statement
      : null;
  const econ = p.economic_analysis || null;
  const ver = p.veracity_analysis || null;

  const econScore = econ?.fattibilita_economica_score ?? p.economic_feasibility_score ?? 65;
  const econVerdict = econ?.verdetto_fattibilita || p.economic_feasibility_verdict || "Valutazione MEF";
  const feasTheme = getFeasibilityTheme(econScore);

  const handleReverify = async () => {
    try {
      setReverifying(true);
      setReverifyMsg(null);
      const updated = await reverifyProposal(p.id);
      setLiveProposal(updated);
      setReverifyMsg("Doppia Verifica AI e Dichiarazione Programmatica aggiornate con successo.");
    } catch (e: any) {
      setReverifyMsg("Impossibile completare la ri-verifica in questo momento.");
    } finally {
      setReverifying(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-3 sm:p-5 bg-slate-950/75 backdrop-blur-sm animate-in fade-in duration-200"
      onClick={onClose}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label={p.dichiarazione_sintesi}
        className="relative w-full max-w-3xl max-h-[92vh] bg-white dark:bg-slate-900 rounded-3xl border border-slate-200 dark:border-slate-800 shadow-2xl flex flex-col overflow-hidden animate-in zoom-in-95 duration-200"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header Bar */}
        <div className="flex items-center justify-between px-5 sm:px-6 py-4 border-b border-slate-100 dark:border-slate-800 shrink-0 gap-2">
          <div className="flex items-center gap-2 flex-wrap min-w-0">
            <span className="w-3.5 h-3.5 rounded-full shrink-0 shadow-xs" style={{ backgroundColor: partyColor }} />
            <span className="font-extrabold text-sm sm:text-base text-slate-900 dark:text-white truncate">
              {p.partito}
            </span>
            <span className="text-slate-300 dark:text-slate-700">•</span>
            <TopicBadge topic={p.macro_argomento} />
            <span className="hidden sm:inline-flex px-2 py-0.5 rounded-md text-[11px] font-semibold bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300">
              {p.tipo_azione}
            </span>
          </div>

          <div className="flex items-center gap-1.5 shrink-0">
            <button
              type="button"
              onClick={handleReverify}
              disabled={reverifying}
              className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl text-[11px] font-bold bg-blue-50 hover:bg-blue-100 dark:bg-blue-950/60 dark:hover:bg-blue-900/60 text-blue-700 dark:text-blue-300 border border-blue-200 dark:border-blue-800 transition-colors disabled:opacity-50"
              title="Riesegui la rielaborazione programmatica e la doppia verifica AI"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${reverifying ? "animate-spin" : ""}`} />
              <span className="hidden sm:inline">{reverifying ? "Analisi AI..." : "Ri-verifica AI"}</span>
            </button>
            <button
              onClick={onClose}
              className="p-1.5 rounded-xl text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
              aria-label="Chiudi"
            >
              <X className="w-5 h-5" />
            </button>
          </div>
        </div>

        {/* Scrollable Body */}
        <div className="flex-1 overflow-y-auto px-5 sm:px-6 py-5 space-y-6">
          {reverifyMsg && (
            <div className="p-3 rounded-xl bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-200 dark:border-emerald-800 text-xs font-semibold text-emerald-800 dark:text-emerald-300 flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4 shrink-0" />
              <span>{reverifyMsg}</span>
            </div>
          )}

          {/* Dichiarazione Programmatica Rielaborata dall'AI */}
          <div className="space-y-3">
            <div className="text-[11px] font-bold uppercase tracking-wider text-blue-600 dark:text-blue-400 flex items-center gap-1.5">
              <Sparkles className="w-3.5 h-3.5" />
              <span>Dichiarazione Programmatica Rielaborata dall'AI</span>
            </div>
            <h2 className="text-lg sm:text-xl font-black text-slate-900 dark:text-white leading-snug">
              {p.dichiarazione_sintesi}
            </h2>

            <div className="p-4 rounded-2xl bg-blue-50/60 dark:bg-blue-950/20 border border-blue-100 dark:border-blue-900/40 space-y-3">
              <p className="text-xs sm:text-sm text-slate-800 dark:text-slate-200 leading-relaxed">
                {progObj?.dichiarazione_programmatica ||
                  `${p.dichiarazione_sintesi}. Posizione programmatica estratta da notizie e dichiarazioni pubbliche di ${p.partito} sul dossier ${p.macro_argomento}.`}
              </p>

              {progObj && (
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 pt-2 border-t border-blue-200/50 dark:border-blue-800/40 text-[11px]">
                  <div className="bg-white/80 dark:bg-slate-900/60 p-2.5 rounded-xl border border-blue-100 dark:border-blue-900/40">
                    <div className="text-[10px] font-bold uppercase text-slate-400">Strumento</div>
                    <div className="font-semibold text-slate-800 dark:text-slate-200 mt-0.5 leading-snug">
                      {progObj.strumento_attuativo || p.tipo_azione}
                    </div>
                  </div>
                  <div className="bg-white/80 dark:bg-slate-900/60 p-2.5 rounded-xl border border-blue-100 dark:border-blue-900/40">
                    <div className="text-[10px] font-bold uppercase text-slate-400">Destinatari</div>
                    <div className="font-semibold text-slate-800 dark:text-slate-200 mt-0.5 leading-snug">
                      {progObj.destinatari || "Cittadini e sistema economico"}
                    </div>
                  </div>
                  <div className="bg-white/80 dark:bg-slate-900/60 p-2.5 rounded-xl border border-blue-100 dark:border-blue-900/40">
                    <div className="text-[10px] font-bold uppercase text-slate-400">Orizzonte</div>
                    <div className="font-semibold text-slate-800 dark:text-slate-200 mt-0.5 leading-snug">
                      {progObj.orizzonte_temporale || "Medio periodo"}
                    </div>
                  </div>
                </div>
              )}

              {(progObj?.evidenza_originale || (p.raw_text && p.raw_text.length > 60)) && (
                <details className="pt-1 text-xs">
                  <summary className="cursor-pointer font-semibold text-blue-700 dark:text-blue-300 flex items-center gap-1.5 select-none">
                    <FileText className="w-3.5 h-3.5" />
                    <span>Mostra notizia / dichiarazione originale da cui l'AI ha estratto la proposta</span>
                  </summary>
                  <p className="mt-2 p-3 rounded-xl bg-white/80 dark:bg-slate-900/70 border border-slate-200/70 dark:border-slate-800 text-[11px] text-slate-600 dark:text-slate-400 leading-relaxed italic">
                    "{progObj?.evidenza_originale || p.raw_text}"
                  </p>
                </details>
              )}
            </div>
          </div>

          {/* ================================================================= */}
          {/* VERIFICA 1: COPERTURE ECONOMICHE & IMPATTO SUL MONDO REALE        */}
          {/* ================================================================= */}
          <section className="p-4 sm:p-5 rounded-2xl bg-slate-50/80 dark:bg-slate-800/35 border border-slate-200 dark:border-slate-800 space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 pb-2 border-b border-slate-200/70 dark:border-slate-700/60">
              <div className="flex items-center gap-2">
                <Coins className="w-4 h-4 text-emerald-600 dark:text-emerald-400 shrink-0" />
                <span className="text-xs font-black uppercase tracking-wider text-slate-800 dark:text-slate-100">
                  Verifica 1 — Coperture Economiche, Impatto Mondo Reale & Fattibilità
                </span>
              </div>
              <span className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-bold border ${feasTheme.bg} ${feasTheme.text}`}>
                <span className="font-mono">{Math.round(econScore)}/100</span>
                <span>•</span>
                <span>{econVerdict}</span>
              </span>
            </div>

            {/* Quantitative Budget Gauges */}
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
              <div className="p-3 rounded-xl bg-white dark:bg-slate-900 border border-slate-200/70 dark:border-slate-800">
                <div className="text-[10px] font-bold uppercase text-slate-400">Copertura Art. 81</div>
                <div className="text-base font-black font-mono text-slate-900 dark:text-white mt-0.5">
                  {econ ? `${Math.round(econ.copertura_percentuale)}%` : "N/D"}
                </div>
              </div>
              <div className="p-3 rounded-xl bg-white dark:bg-slate-900 border border-slate-200/70 dark:border-slate-800">
                <div className="text-[10px] font-bold uppercase text-slate-400">Quota PIL (2.120 Mld)</div>
                <div className="text-base font-black font-mono text-slate-900 dark:text-white mt-0.5">
                  {econ && econ.impatto_pil_pct > 0 ? `${econ.impatto_pil_pct}%` : "0% (Neutro)"}
                </div>
              </div>
              <div className="p-3 rounded-xl bg-white dark:bg-slate-900 border border-slate-200/70 dark:border-slate-800">
                <div className="text-[10px] font-bold uppercase text-slate-400">% Manovra Annua</div>
                <div className="text-base font-black font-mono text-slate-900 dark:text-white mt-0.5">
                  {econ && econ.impatto_manovra_pct > 0 ? `${econ.impatto_manovra_pct}%` : "0%"}
                </div>
              </div>
              <div className="p-3 rounded-xl bg-white dark:bg-slate-900 border border-slate-200/70 dark:border-slate-800">
                <div className="text-[10px] font-bold uppercase text-slate-400">Impatto Deficit/PIL</div>
                <div className="text-base font-black font-mono text-slate-900 dark:text-white mt-0.5">
                  {econ && econ.impatto_deficit_pil_punti > 0 ? `+${econ.impatto_deficit_pil_punti} pp` : "0.0 pp"}
                </div>
              </div>
            </div>

            {/* Cost & Funding Source */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div className="p-3.5 rounded-xl bg-white dark:bg-slate-900 border border-slate-200/70 dark:border-slate-800 space-y-1">
                <span className="text-[10px] font-bold uppercase text-slate-400">Costo Stimato</span>
                <p className="text-xs sm:text-sm font-bold text-slate-900 dark:text-white">
                  {p.costo_stimato || "Non quantificato"}
                </p>
              </div>
              <div className="p-3.5 rounded-xl bg-white dark:bg-slate-900 border border-slate-200/70 dark:border-slate-800 space-y-1">
                <div className="flex items-center justify-between gap-1">
                  <span className="text-[10px] font-bold uppercase text-slate-400">Coperture Dichiarate</span>
                  {econ?.classificazione_copertura && (
                    <span className="text-[9px] font-bold px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300">
                      {econ.classificazione_copertura}
                    </span>
                  )}
                </div>
                <p className="text-xs font-medium text-slate-800 dark:text-slate-200 leading-relaxed">
                  {p.coperture_dichiarate || "Non specificate"}
                </p>
              </div>
            </div>

            {econ?.da_dove_arrivano_i_soldi && (
              <div className="p-3.5 rounded-xl bg-white dark:bg-slate-900 border border-slate-200/70 dark:border-slate-800 space-y-1">
                <div className="text-[11px] font-bold text-slate-700 dark:text-slate-200 flex items-center gap-1.5">
                  <Scale className="w-3.5 h-3.5 text-emerald-600" />
                  <span>Da dove prenderebbe i soldi (Audit Art. 81 Cost. & UPB)</span>
                </div>
                <p className="text-xs text-slate-600 dark:text-slate-300 leading-relaxed">
                  {econ.da_dove_arrivano_i_soldi}
                </p>
              </div>
            )}

            {/* 4-Axis Real-World Impact Grid */}
            {econ?.impatto_mondo_reale && (
              <div className="space-y-2">
                <div className="text-[11px] font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400 flex items-center gap-1.5">
                  <Globe2 className="w-3.5 h-3.5 text-blue-500" />
                  <span>Come influenzerebbe il mondo reale (Simulazione su 4 Assi)</span>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                  <div className="p-3 rounded-xl bg-white dark:bg-slate-900 border border-slate-200/70 dark:border-slate-800 space-y-1">
                    <div className="text-[11px] font-bold text-slate-800 dark:text-slate-100 flex items-center gap-1.5">
                      <Landmark className="w-3.5 h-3.5 text-indigo-500" />
                      <span>Conti Pubblici, Spread & UE</span>
                    </div>
                    <p className="text-[11px] text-slate-600 dark:text-slate-300 leading-relaxed">
                      {econ.impatto_mondo_reale.conti_pubblici_mercati}
                    </p>
                  </div>
                  <div className="p-3 rounded-xl bg-white dark:bg-slate-900 border border-slate-200/70 dark:border-slate-800 space-y-1">
                    <div className="text-[11px] font-bold text-slate-800 dark:text-slate-100 flex items-center gap-1.5">
                      <Users className="w-3.5 h-3.5 text-emerald-500" />
                      <span>Famiglie, Salari & Lavoro</span>
                    </div>
                    <p className="text-[11px] text-slate-600 dark:text-slate-300 leading-relaxed">
                      {econ.impatto_mondo_reale.famiglie_lavoro}
                    </p>
                  </div>
                  <div className="p-3 rounded-xl bg-white dark:bg-slate-900 border border-slate-200/70 dark:border-slate-800 space-y-1">
                    <div className="text-[11px] font-bold text-slate-800 dark:text-slate-100 flex items-center gap-1.5">
                      <Briefcase className="w-3.5 h-3.5 text-amber-500" />
                      <span>Imprese & Competitività</span>
                    </div>
                    <p className="text-[11px] text-slate-600 dark:text-slate-300 leading-relaxed">
                      {econ.impatto_mondo_reale.imprese_economia}
                    </p>
                  </div>
                  <div className="p-3 rounded-xl bg-white dark:bg-slate-900 border border-slate-200/70 dark:border-slate-800 space-y-1">
                    <div className="text-[11px] font-bold text-slate-800 dark:text-slate-100 flex items-center gap-1.5">
                      <Globe className="w-3.5 h-3.5 text-cyan-500" />
                      <span>Servizi, Ambiente & Mondo</span>
                    </div>
                    <p className="text-[11px] text-slate-600 dark:text-slate-300 leading-relaxed">
                      {econ.impatto_mondo_reale.servizi_societa_mondo}
                    </p>
                  </div>
                </div>
              </div>
            )}
          </section>

          {/* ================================================================= */}
          {/* VERIFICA 2: VERIDICITÀ DELLE IDEE & FONDATEZZA IPOTESI/TEORIE     */}
          {/* ================================================================= */}
          <section className="p-4 sm:p-5 rounded-2xl bg-slate-50/80 dark:bg-slate-800/35 border border-slate-200 dark:border-slate-800 space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 pb-2 border-b border-slate-200/70 dark:border-slate-700/60">
              <div className="flex items-center gap-2">
                <FlaskConical className="w-4 h-4 text-blue-600 dark:text-blue-400 shrink-0" />
                <div>
                  <span className="text-xs font-black uppercase tracking-wider text-slate-800 dark:text-slate-100 block">
                    Verifica 2 — Veridicità delle Idee & Fondatezza Teorico-Empirica
                  </span>
                  {ver?.fondatezza_teorica_label && (
                    <span className="text-[11px] font-semibold text-blue-600 dark:text-blue-400">
                      {ver.fondatezza_teorica_label}
                    </span>
                  )}
                </div>
              </div>
              <StatusBadge status={p.fact_check_status} score={p.truth_score} size="md" />
            </div>

            {/* 4 Epistemic Dimension Gauges */}
            {ver?.dimensioni_epistemiche && (
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
                {[
                  { label: "Evidenza Empirica", val: ver.dimensioni_epistemiche.evidenza_empirica },
                  { label: "Solidità Teorica", val: ver.dimensioni_epistemiche.solidita_teoria },
                  { label: "Coerenza Giuridica", val: ver.dimensioni_epistemiche.coerenza_giuridica },
                  { label: "Realismo Operativo", val: ver.dimensioni_epistemiche.realismo_operativo },
                ].map((dim) => (
                  <div
                    key={dim.label}
                    className="p-2.5 rounded-xl bg-white dark:bg-slate-900 border border-slate-200/70 dark:border-slate-800 space-y-1.5"
                  >
                    <div className="flex items-center justify-between text-[10px]">
                      <span className="font-bold text-slate-500">{dim.label}</span>
                      <span className="font-mono font-black text-slate-900 dark:text-white">{dim.val}%</span>
                    </div>
                    <div className="h-1.5 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                      <div
                        className={`h-full rounded-full ${
                          dim.val >= 75 ? "bg-emerald-500" : dim.val >= 50 ? "bg-amber-500" : "bg-rose-500"
                        }`}
                        style={{ width: `${Math.min(100, Math.max(4, dim.val))}%` }}
                      />
                    </div>
                  </div>
                ))}
              </div>
            )}

            {/* Underlying Assumptions Breakdown */}
            {ver?.ipotesi_sottostanti && ver.ipotesi_sottostanti.length > 0 && (
              <div className="space-y-2">
                <div className="text-[11px] font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                  Ipotesi & Teorie Sottostanti Verificate
                </div>
                <div className="space-y-2">
                  {ver.ipotesi_sottostanti.map((ass, idx) => {
                    const badge = getAssumptionBadge(ass.valutazione);
                    return (
                      <div
                        key={idx}
                        className="p-3 rounded-xl bg-white dark:bg-slate-900 border border-slate-200/70 dark:border-slate-800 space-y-1.5"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="text-xs font-bold text-slate-900 dark:text-white">{ass.ipotesi}</span>
                          <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold border ${badge.cls}`}>
                            {badge.icon}
                            <span>{ass.valutazione}</span>
                          </span>
                        </div>
                        <p className="text-[11px] text-slate-600 dark:text-slate-300 leading-relaxed">
                          {ass.spiegazione}
                        </p>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}

            {/* Supporting vs Critical Evidence */}
            {ver && (ver.evidenze_a_supporto.length > 0 || ver.evidenze_critiche.length > 0) && (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                {ver.evidenze_a_supporto.length > 0 && (
                  <div className="p-3 rounded-xl bg-emerald-50/60 dark:bg-emerald-950/20 border border-emerald-200/60 dark:border-emerald-900/40 space-y-1.5">
                    <div className="text-[10px] font-bold uppercase tracking-wider text-emerald-700 dark:text-emerald-300 flex items-center gap-1">
                      <CheckCircle2 className="w-3.5 h-3.5" />
                      <span>Evidenze Reali a Supporto</span>
                    </div>
                    <ul className="space-y-1 text-[11px] text-emerald-900 dark:text-emerald-200 list-disc pl-4">
                      {ver.evidenze_a_supporto.map((e, i) => (
                        <li key={i}>{e}</li>
                      ))}
                    </ul>
                  </div>
                )}
                {ver.evidenze_critiche.length > 0 && (
                  <div className="p-3 rounded-xl bg-amber-50/60 dark:bg-amber-950/20 border border-amber-200/60 dark:border-amber-900/40 space-y-1.5">
                    <div className="text-[10px] font-bold uppercase tracking-wider text-amber-800 dark:text-amber-300 flex items-center gap-1">
                      <AlertTriangle className="w-3.5 h-3.5" />
                      <span>Limiti Empirici & Contro-Evidenze</span>
                    </div>
                    <ul className="space-y-1 text-[11px] text-amber-950 dark:text-amber-200 list-disc pl-4">
                      {ver.evidenze_critiche.map((e, i) => (
                        <li key={i}>{e}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            )}

            {p.fact_check_motivazione && (
              <p className="text-xs text-slate-600 dark:text-slate-300 leading-relaxed pt-1">
                <strong className="text-slate-800 dark:text-slate-100">Sintesi istituzionale: </strong>
                {p.fact_check_motivazione}
              </p>
            )}

            {p.fact_check_fonte && (
              <div className="pt-2 border-t border-slate-200/60 dark:border-slate-700/60 flex items-center justify-between text-xs gap-2">
                <span className="text-slate-500 text-[11px] shrink-0">Benchmark ufficiale di riferimento:</span>
                {/^https?:\/\//i.test(p.fact_check_fonte.trim()) ? (
                  <a
                    href={p.fact_check_fonte}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1 text-blue-600 dark:text-blue-400 hover:underline font-semibold"
                  >
                    <span>Consulta Fonte Istituzionale</span>
                    <ExternalLink className="w-3.5 h-3.5" />
                  </a>
                ) : (
                  <span className="text-slate-700 dark:text-slate-300 font-medium text-right">{p.fact_check_fonte}</span>
                )}
              </div>
            )}
          </section>
        </div>

        {/* Footer */}
        <div className="px-5 sm:px-6 py-3.5 bg-slate-50 dark:bg-slate-950/50 border-t border-slate-100 dark:border-slate-800 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs shrink-0">
          <div className="flex items-center gap-2 text-slate-500">
            <Calendar className="w-3.5 h-3.5" />
            <span>Rilevamento: {formattedDate}</span>
            <span className="text-slate-300 dark:text-slate-700">•</span>
            <span className="font-medium text-slate-700 dark:text-slate-300">{p.fonte_testata || "Archivio Ufficiale"}</span>
          </div>

          {p.fonte_url && /^https?:\/\//i.test(p.fonte_url.trim()) && (
            <a
              href={p.fonte_url}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center justify-center gap-2 px-4 py-2 rounded-xl text-xs font-bold bg-slate-900 hover:bg-slate-800 dark:bg-white dark:hover:bg-slate-100 text-white dark:text-slate-950 transition-all shadow-xs"
            >
              <span>Apri Fonte Web Originale</span>
              <ExternalLink className="w-3.5 h-3.5" />
            </a>
          )}
        </div>
      </div>
    </div>
  );
}
