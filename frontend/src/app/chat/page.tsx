"use client";

import React, { useState, useRef, useEffect } from "react";
import {
  Bot,
  Send,
  BookOpen,
  RotateCcw,
  Copy,
  Check,
  Share2,
  Download,
  ChevronDown,
  ChevronUp,
  Cpu,
  CheckCircle2,
  ExternalLink,
  Globe,
  Square,
  Sparkles,
  Coins,
  FlaskConical,
  TrendingUp,
  Scale,
  Layers,
} from "lucide-react";
import { API_BASE_URL, CitationItem, fetchParties, PoliticalParty } from "@/lib/api";
import { MarkdownMessage } from "@/components/MarkdownMessage";

interface ChatStep {
  step: string;
  message: string;
  completed?: boolean;
}

interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  citations?: CitationItem[];
  followups?: string[];
  disclaimer?: string;
  timestamp: string;
  steps?: ChatStep[];
  latencyMs?: number;
}

const AI_MODES = [
  { id: "comparativo", label: "Comparativo", icon: <Layers className="w-3 h-3" /> },
  { id: "confronto_diretto", label: "Testa a Testa", icon: <Scale className="w-3 h-3" /> },
  { id: "simulazione_impatto", label: "Coperture & Impatto Mondo", icon: <Coins className="w-3 h-3" /> },
  { id: "fact_check", label: "Veridicità & Teorie", icon: <FlaskConical className="w-3 h-3" /> },
  { id: "sondaggi_trend", label: "Sondaggi & Stime AI", icon: <TrendingUp className="w-3 h-3" /> },
];

const MACRO_TOPICS = [
  "Tutti",
  "Fisco",
  "Lavoro",
  "Sanità",
  "Pensioni",
  "Energia",
  "Istruzione",
  "Istituzioni",
  "Immigrazione",
  "Politica Estera",
  "Diritti Civili",
  "Infrastrutture",
];

const STARTER_PROMPTS = [
  {
    title: "Impatto Mondo: Flat Tax 15%",
    query: "Da dove prenderebbe i soldi la Flat Tax al 15% estesa a tutti, come influenzerebbe il mondo reale ed è realisticamente fattibile?",
    mode: "simulazione_impatto",
  },
  {
    title: "Teorie Reali: Nucleare vs Rinnovabili",
    query: "Su quali ipotesi e teorie scientifiche si basano il nucleare SMR e il 100% rinnovabili? Cosa dicono IPCC e Terna?",
    mode: "fact_check",
  },
  {
    title: "Sondaggi 12 Istituti & Stime +90g",
    query: "Quali sono gli ultimi sondaggi nazionali su 12 istituti, gli House Effects e le stime AI a 90 giorni?",
    mode: "sondaggi_trend",
  },
  {
    title: "Simula PD + M5S + AVS + Azione",
    query: "Quanto fanno insieme PD, M5S, AVS e Azione nei sondaggi attuali e nella stima AI a 90 giorni?",
    mode: "sondaggi_trend",
  },
  {
    title: "FdI vs PD: Fisco & Sanità",
    query: "Quali sono le differenze tra Fratelli d'Italia e il PD su cuneo fiscale, IRPEF e sanità pubblica?",
    mode: "confronto_diretto",
  },
  {
    title: "Impatto Reale: Quota 41",
    query: "Cosa succederebbe ai conti pubblici e al mercato del lavoro con Quota 41 pura? Da dove arriverebbero i soldi?",
    mode: "simulazione_impatto",
  },
  {
    title: "Classifica Veridicità & Coperture",
    query: "Quali partiti hanno il punteggio più alto di veridicità e coperture finanziarie MEF?",
    mode: "fact_check",
  },
];

const DEFAULT_WELCOME: Message = {
  id: "welcome-1",
  role: "assistant",
  content:
    "Benvenuto su **PoliticLens AI v2 — Motore di Intelligence Politica & Doppia Verifica**.\n\nPuoi interrogarmi con ricerca ibrida **BM25+ & RRF** su tutte le dichiarazioni programmatiche (2022–oggi) usando **5 modalità specializzate**:\n- **Coperture & Impatto sul Mondo Reale**: simula da dove arriverebbero i soldi (Art. 81 Cost. / UPB) e l'impatto su conti pubblici, famiglie, imprese e società;\n- **Veridicità & Teorie**: verifica se le idee si basano su ipotesi reali (ISTAT, Eurostat, INPS, IPCC, Costituzione);\n- **Sondaggi & Stime AI**: consulta 12 istituti nazionali, House Effects, proiezioni a 90 giorni e simula qualsiasi somma di coalizione.",
  timestamp: "Oggi",
};

export default function ChatPage() {
  const [messages, setMessages] = useState<Message[]>([DEFAULT_WELCOME]);
  const [input, setInput] = useState("");
  const [mode, setMode] = useState<string>("comparativo");
  const [filterParty, setFilterParty] = useState<string>("Tutti");
  const [filterTopic, setFilterTopic] = useState<string>("Tutti");
  const [enableWebSearch, setEnableWebSearch] = useState<boolean>(false);
  const [parties, setParties] = useState<PoliticalParty[]>([]);
  const [loading, setLoading] = useState(false);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [activeSteps, setActiveSteps] = useState<ChatStep[]>([]);
  const [isAccordionOpen, setIsAccordionOpen] = useState(true);
  const [providerLabel, setProviderLabel] = useState<string>("PoliticLens AI v2");
  const [showScrollBottomBtn, setShowScrollBottomBtn] = useState(false);

  const messagesEndRef = useRef<HTMLDivElement>(null);
  const chatContainerRef = useRef<HTMLDivElement>(null);
  const isUserScrollingRef = useRef<boolean>(false);
  const abortControllerRef = useRef<AbortController | null>(null);

  const handleScroll = () => {
    const container = chatContainerRef.current;
    if (!container) return;
    const distanceFromBottom = container.scrollHeight - container.scrollTop - container.clientHeight;
    const isScrolledUp = distanceFromBottom > 30;
    isUserScrollingRef.current = isScrolledUp;
    setShowScrollBottomBtn(isScrolledUp);
  };

  const scrollToBottom = (force = false) => {
    if (force) {
      isUserScrollingRef.current = false;
      setShowScrollBottomBtn(false);
    }
    if (!isUserScrollingRef.current && chatContainerRef.current) {
      chatContainerRef.current.scrollTop = chatContainerRef.current.scrollHeight;
    }
  };

  useEffect(() => {
    const container = chatContainerRef.current;
    if (!container) return;
    const onWheel = (e: WheelEvent) => {
      if (e.deltaY < 0) {
        isUserScrollingRef.current = true;
        setShowScrollBottomBtn(true);
      } else if (e.deltaY > 0) {
        const dist = container.scrollHeight - container.scrollTop - container.clientHeight;
        if (dist <= 30) {
          isUserScrollingRef.current = false;
          setShowScrollBottomBtn(false);
        }
      }
    };
    let touchStartY = 0;
    const onTouchStart = (e: TouchEvent) => {
      touchStartY = e.touches[0].clientY;
    };
    const onTouchMove = (e: TouchEvent) => {
      if (e.touches[0].clientY > touchStartY + 8) {
        isUserScrollingRef.current = true;
        setShowScrollBottomBtn(true);
      }
    };
    container.addEventListener("wheel", onWheel, { passive: true });
    container.addEventListener("touchstart", onTouchStart, { passive: true });
    container.addEventListener("touchmove", onTouchMove, { passive: true });
    return () => {
      container.removeEventListener("wheel", onWheel);
      container.removeEventListener("touchstart", onTouchStart);
      container.removeEventListener("touchmove", onTouchMove);
    };
  }, []);

  useEffect(() => {
    try {
      const saved = localStorage.getItem("politiclens_chat_history_v2");
      if (saved) {
        const parsed = JSON.parse(saved);
        if (Array.isArray(parsed) && parsed.length > 0) setMessages(parsed);
      }
    } catch {}

    fetch(`${API_BASE_URL}/api/chat/provider`)
      .then((res) => res.json())
      .then((data) => {
        if (data?.label) setProviderLabel(data.label);
      })
      .catch(() => {});

    fetchParties()
      .then((list) => setParties(list))
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (messages.length > 1) {
      try {
        localStorage.setItem("politiclens_chat_history_v2", JSON.stringify(messages.slice(-24)));
      } catch {}
    }
  }, [messages]);

  useEffect(() => {
    scrollToBottom(false);
  }, [messages, loading, activeSteps]);

  const handleStopStreaming = () => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
    setLoading(false);
  };

  const handleSend = async (textToSend?: string, selectedMode?: string) => {
    const queryText = (textToSend || input).trim();
    if (!queryText || loading) return;

    const currentMode = selectedMode || mode;
    if (selectedMode && selectedMode !== mode) setMode(selectedMode);

    const userMsg: Message = {
      id: `user-${Date.now()}`,
      role: "user",
      content: queryText,
      timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
    };

    setMessages((prev) => [...prev, userMsg]);
    if (!textToSend) setInput("");
    setLoading(true);
    setActiveSteps([]);
    setIsAccordionOpen(true);
    setTimeout(() => scrollToBottom(true), 30);

    const assistantMsgId = `assistant-${Date.now()}`;
    let streamedContent = "";
    let capturedCitations: CitationItem[] = [];
    let capturedFollowups: string[] = [];
    const collectedSteps: ChatStep[] = [];

    const historyPayload = messages
      .filter((m) => !m.id.startsWith("welcome-"))
      .slice(-8)
      .map((m) => ({ role: m.role, content: m.content }));

    const controller = new AbortController();
    abortControllerRef.current = controller;

    try {
      const response = await fetch(`${API_BASE_URL}/api/chat/stream`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        signal: controller.signal,
        body: JSON.stringify({
          question: queryText,
          mode: currentMode,
          filter_party: filterParty !== "Tutti" ? filterParty : undefined,
          filter_macro_argomento: filterTopic !== "Tutti" ? filterTopic : undefined,
          enable_web_search: enableWebSearch,
          history: historyPayload,
        }),
      });

      if (!response.ok || !response.body) {
        throw new Error("HTTP error connecting to streaming endpoint");
      }

      setMessages((prev) => [
        ...prev,
        {
          id: assistantMsgId,
          role: "assistant",
          content: "",
          citations: [],
          followups: [],
          timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
          steps: [],
        },
      ]);

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const events = buffer.split("\n\n");
        buffer = events.pop() || "";

        for (const rawEvent of events) {
          if (!rawEvent.trim()) continue;
          const lines = rawEvent.split("\n");
          let eventType = "";
          let dataStr = "";

          for (const line of lines) {
            if (line.startsWith("event: ")) eventType = line.substring(7).trim();
            else if (line.startsWith("data: ")) dataStr = line.substring(6).trim();
          }

          if (eventType === "step") {
            try {
              const stepObj = JSON.parse(dataStr);
              collectedSteps.push({ ...stepObj, completed: true });
              setActiveSteps([...collectedSteps]);
            } catch {}
          } else if (eventType === "citations") {
            try {
              capturedCitations = JSON.parse(dataStr);
              setMessages((prev) =>
                prev.map((m) => (m.id === assistantMsgId ? { ...m, citations: capturedCitations } : m))
              );
            } catch {}
          } else if (eventType === "token") {
            try {
              const tokenObj = JSON.parse(dataStr);
              streamedContent += tokenObj.token;
              setMessages((prev) =>
                prev.map((m) => (m.id === assistantMsgId ? { ...m, content: streamedContent } : m))
              );
            } catch {}
          } else if (eventType === "followups") {
            try {
              capturedFollowups = JSON.parse(dataStr);
              setMessages((prev) =>
                prev.map((m) => (m.id === assistantMsgId ? { ...m, followups: capturedFollowups } : m))
              );
            } catch {}
          } else if (eventType === "done") {
            let latencyMs: number | undefined;
            try {
              const meta = JSON.parse(dataStr);
              latencyMs = meta.latency_ms;
            } catch {}
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantMsgId
                  ? { ...m, content: streamedContent, steps: collectedSteps, followups: capturedFollowups, latencyMs }
                  : m
              )
            );
          }
        }
      }
    } catch (err: any) {
      if (err?.name !== "AbortError") {
        console.error("[Streaming Error]", err);
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantMsgId
              ? {
                  ...m,
                  content:
                    streamedContent ||
                    "Si è verificato un errore temporaneo nel flusso streaming. Riprova tra qualche istante.",
                }
              : m
          )
        );
      }
    } finally {
      abortControllerRef.current = null;
      setLoading(false);
      setActiveSteps([]);
    }
  };

  const handleCopy = (content: string, id: string) => {
    if (typeof navigator !== "undefined" && navigator.clipboard) {
      navigator.clipboard.writeText(content);
      setCopiedId(id);
      setTimeout(() => setCopiedId(null), 2000);
    }
  };

  const handleExportMarkdown = (msg: Message) => {
    const text = `# Risposta PoliticLens AI v2 - ${msg.timestamp}\n\n${msg.content}\n\n---\n*Fonte: PoliticLens Institutional Intelligence*`;
    const blob = new Blob([text], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `politiclens_ai_${Date.now()}.md`;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  };

  const handleShare = async (msg: Message) => {
    if (typeof navigator !== "undefined" && navigator.share) {
      try {
        await navigator.share({
          title: "PoliticLens AI - Intelligence Politica",
          text: msg.content.substring(0, 200) + "...",
          url: window.location.href,
        });
      } catch {}
    } else {
      handleCopy(window.location.href, msg.id);
    }
  };

  const handleReset = () => {
    localStorage.removeItem("politiclens_chat_history_v2");
    setMessages([
      {
        id: `welcome-${Date.now()}`,
        role: "assistant",
        content: "Conversazione azzerata. Seleziona una delle 5 modalità AI o poni una nuova domanda.",
        timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
      },
    ]);
  };

  return (
    <div className="max-w-5xl mx-auto px-3 sm:px-6 py-2 sm:py-4 flex flex-col h-[calc(100dvh-5.5rem)] md:h-[calc(100vh-8.5rem)]">
      {/* Header Bar */}
      <div className="flex items-center justify-between pb-3 border-b border-slate-200 dark:border-slate-800 shrink-0 gap-2">
        <div className="flex items-center gap-2.5 min-w-0">
          <div className="w-9 h-9 rounded-xl bg-slate-900 dark:bg-white text-white dark:text-slate-900 flex items-center justify-center font-bold shadow-xs shrink-0">
            <Bot className="w-5 h-5" />
          </div>
          <div className="min-w-0">
            <div className="flex items-center gap-2 flex-wrap">
              <h1 className="font-extrabold text-sm sm:text-base text-slate-900 dark:text-white">
                PoliticLens AI v2
              </h1>
              <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 dark:bg-emerald-950/80 dark:text-emerald-300 border border-emerald-300 dark:border-emerald-800">
                Hybrid BM25+RRF • Dual Verify
              </span>
            </div>
            <p className="text-[11px] text-slate-500 dark:text-slate-400 flex items-center gap-1 truncate">
              <Cpu className="w-3 h-3 text-blue-500 shrink-0" />
              <span className="truncate">{providerLabel}</span>
            </p>
          </div>
        </div>

        <button
          onClick={handleReset}
          className="p-2 rounded-xl text-slate-500 hover:text-slate-800 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors flex items-center gap-1.5 text-xs font-semibold shrink-0"
          title="Azzera conversazione"
        >
          <RotateCcw className="w-3.5 h-3.5" />
          <span className="hidden sm:inline">Nuova Chat</span>
        </button>
      </div>

      {/* Mode Selector + Scope Filters + Web Toggle + Starter Chips */}
      <div className="flex flex-col gap-2 py-2.5 shrink-0 border-b border-slate-100 dark:border-slate-800/60">
        <div className="flex items-center justify-between gap-2 flex-wrap">
          <div className="flex items-center gap-1.5 flex-wrap">
            {AI_MODES.map((m) => (
              <button
                key={m.id}
                type="button"
                onClick={() => setMode(m.id)}
                disabled={loading}
                className={`inline-flex items-center gap-1 text-[11px] px-2.5 py-1 rounded-lg font-semibold transition-all border ${
                  mode === m.id
                    ? "bg-blue-600 text-white border-blue-600 shadow-2xs"
                    : "bg-slate-50 dark:bg-slate-800/80 text-slate-600 dark:text-slate-300 border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-700"
                }`}
              >
                {m.icon}
                <span>{m.label}</span>
              </button>
            ))}
          </div>

          {/* Scope Filters & Live Web Toggle */}
          <div className="flex items-center gap-1.5 flex-wrap">
            <select
              value={filterParty}
              onChange={(e) => setFilterParty(e.target.value)}
              className="text-[11px] bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg px-2 py-1 text-slate-700 dark:text-slate-300 font-medium max-w-[130px]"
              title="Restringi ricerca a un partito"
            >
              <option value="Tutti">Partito: Tutti</option>
              {parties.map((p) => (
                <option key={p.id} value={p.name}>
                  {p.name}
                </option>
              ))}
            </select>

            <select
              value={filterTopic}
              onChange={(e) => setFilterTopic(e.target.value)}
              className="text-[11px] bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg px-2 py-1 text-slate-700 dark:text-slate-300 font-medium"
              title="Restringi ricerca a un macro-tema"
            >
              {MACRO_TOPICS.map((t) => (
                <option key={t} value={t}>
                  {t === "Tutti" ? "Tema: Tutti" : t}
                </option>
              ))}
            </select>

            <button
              type="button"
              onClick={() => setEnableWebSearch((v) => !v)}
              className={`inline-flex items-center gap-1 text-[11px] px-2.5 py-1 rounded-lg font-semibold border transition-all ${
                enableWebSearch
                  ? "bg-emerald-50 text-emerald-700 border-emerald-300 dark:bg-emerald-950/60 dark:text-emerald-300 dark:border-emerald-800"
                  : "bg-slate-50 dark:bg-slate-800 text-slate-500 dark:text-slate-400 border-slate-200 dark:border-slate-700"
              }`}
              title="Integra in tempo reale anche le notizie fresche da Google News e Open Web"
            >
              <Globe className="w-3 h-3" />
              <span>Web Live {enableWebSearch ? "ON" : "OFF"}</span>
            </button>
          </div>
        </div>

        <div className="flex items-center gap-1.5 overflow-x-auto scrollbar-none pb-0.5">
          <span className="text-[10px] font-bold text-slate-400 shrink-0 uppercase tracking-wider">
            Prompt:
          </span>
          {STARTER_PROMPTS.map((p, idx) => (
            <button
              key={idx}
              onClick={() => handleSend(p.query, p.mode)}
              disabled={loading}
              className="shrink-0 text-[11px] px-2.5 py-1 rounded-full bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-300 border border-slate-200 dark:border-slate-700 hover:bg-blue-50 dark:hover:bg-slate-700 hover:border-blue-300 transition-all disabled:opacity-50 font-medium"
            >
              {p.title}
            </button>
          ))}
        </div>
      </div>

      {/* Messages Scroll Area */}
      <div
        ref={chatContainerRef}
        onScroll={handleScroll}
        className="flex-1 overflow-y-auto overscroll-contain touch-pan-y py-4 space-y-4 pr-1 relative"
      >
        {messages.map((msg, msgIndex) => (
          <div
            key={msg.id}
            className={`flex flex-col ${msg.role === "user" ? "items-end" : "items-start"}`}
          >
            <div
              className={`max-w-[94%] sm:max-w-[88%] rounded-2xl px-4 py-3.5 shadow-xs transition-all ${
                msg.role === "user"
                  ? "bg-blue-600 text-white rounded-br-xs"
                  : "bg-white dark:bg-slate-900 text-slate-900 dark:text-white border border-slate-200/80 dark:border-slate-800 rounded-bl-xs"
              }`}
            >
              {msg.role === "user" ? (
                <p className="text-xs sm:text-sm font-medium whitespace-pre-wrap leading-relaxed">{msg.content}</p>
              ) : (
                <div className="space-y-3">
                  {msg.steps && msg.steps.length > 0 && (
                    <div className="p-2.5 rounded-xl bg-slate-50 dark:bg-slate-800/50 border border-slate-200/60 dark:border-slate-700/60 text-xs">
                      <div className="flex items-center justify-between gap-1.5 font-bold text-slate-600 dark:text-slate-300 mb-1">
                        <span className="flex items-center gap-1.5">
                          <CheckCircle2 className="w-3.5 h-3.5 text-emerald-500" />
                          <span>Pipeline AI Completata ({msg.steps.length} strumenti)</span>
                        </span>
                        {msg.latencyMs && (
                          <span className="text-[10px] font-mono text-slate-400">{Math.round(msg.latencyMs)} ms</span>
                        )}
                      </div>
                      <div className="space-y-0.5 text-[11px] text-slate-500 dark:text-slate-400">
                        {msg.steps.map((st, sIdx) => (
                          <div key={sIdx} className="flex items-center gap-1.5">
                            <span className="w-1 h-1 rounded-full bg-emerald-500" />
                            <span>{st.message}</span>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {msg.content ? (
                    <MarkdownMessage content={msg.content} />
                  ) : (
                    <div className="flex items-center gap-2 text-xs text-slate-400 py-1">
                      <div className="w-2 h-2 rounded-full bg-blue-500 animate-ping" />
                      <span>Elaborazione AI in tempo reale...</span>
                    </div>
                  )}

                  {/* Enriched Citations Grid */}
                  {msg.citations && msg.citations.length > 0 && (
                    <div className="mt-3 pt-3 border-t border-slate-100 dark:border-slate-800/80">
                      <div className="flex items-center gap-1.5 text-[11px] font-bold text-slate-500 dark:text-slate-400 mb-2">
                        <BookOpen className="w-3.5 h-3.5 text-blue-500" />
                        <span>Fonti, Atti & Doppia Verifica Citati ({msg.citations.length})</span>
                      </div>
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                        {msg.citations.map((c, cIdx) => (
                          <a
                            key={cIdx}
                            href={c.fonte_url || "#"}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="p-2.5 rounded-xl bg-slate-50 dark:bg-slate-800/60 border border-slate-200/60 dark:border-slate-700/60 hover:border-blue-300 dark:hover:border-blue-600 transition-colors flex flex-col justify-between group"
                          >
                            <div>
                              <div className="flex items-center justify-between text-[10px] font-bold mb-1">
                                <span className="text-blue-600 dark:text-blue-400">{c.partito}</span>
                                <span className="text-slate-400">{c.timestamp}</span>
                              </div>
                              <p className="text-xs text-slate-700 dark:text-slate-300 font-medium leading-relaxed">
                                {c.sintesi}
                              </p>
                            </div>
                            <div className="mt-2 flex items-center justify-between gap-1 text-[10px] text-slate-400 flex-wrap">
                              <div className="flex items-center gap-1.5">
                                <span className="font-semibold text-emerald-600 dark:text-emerald-400">
                                  {c.truth_score !== undefined && c.truth_score !== null ? `${Math.round(c.truth_score)}% ` : ""}
                                  {c.fact_check_status}
                                </span>
                                {c.economic_feasibility_score !== undefined && c.economic_feasibility_score !== null && (
                                  <span className="px-1.5 py-0.2 rounded bg-blue-100/70 dark:bg-blue-950 text-blue-700 dark:text-blue-300 font-mono font-bold">
                                    Fatt. {Math.round(c.economic_feasibility_score)}%
                                  </span>
                                )}
                              </div>
                              <span className="inline-flex items-center gap-0.5 group-hover:text-blue-500">
                                <span>{c.fonte_testata || "Atti Ufficiali"}</span>
                                <ExternalLink className="w-2.5 h-2.5" />
                              </span>
                            </div>
                          </a>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* Contextual AI Follow-Up Suggestions (shown on latest assistant message) */}
                  {msgIndex === messages.length - 1 && !loading && msg.followups && msg.followups.length > 0 && (
                    <div className="mt-3 pt-3 border-t border-slate-100 dark:border-slate-800/80 space-y-1.5">
                      <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400 flex items-center gap-1">
                        <Sparkles className="w-3 h-3 text-blue-500" />
                        <span>Approfondisci con 1 clic:</span>
                      </div>
                      <div className="flex flex-col gap-1.5">
                        {msg.followups.map((fq, fIdx) => (
                          <button
                            key={fIdx}
                            type="button"
                            onClick={() => handleSend(fq)}
                            className="text-left text-xs px-3 py-2 rounded-xl bg-blue-50/60 hover:bg-blue-100/70 dark:bg-blue-950/30 dark:hover:bg-blue-900/40 border border-blue-200/60 dark:border-blue-800/60 text-blue-900 dark:text-blue-200 font-medium transition-colors"
                          >
                            → {fq}
                          </button>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* Bottom Action Toolbar */}
                  <div className="mt-2 pt-2 flex items-center justify-between text-[11px] text-slate-400 border-t border-slate-100 dark:border-slate-800/50">
                    <span>{msg.timestamp}</span>
                    <div className="flex items-center gap-1">
                      <button
                        onClick={() => handleCopy(msg.content, msg.id)}
                        className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 hover:text-slate-700 dark:hover:text-slate-200 transition-colors flex items-center gap-1 text-[10px]"
                      >
                        {copiedId === msg.id ? (
                          <>
                            <Check className="w-3 h-3 text-emerald-500" />
                            <span className="text-emerald-500">Copiato</span>
                          </>
                        ) : (
                          <>
                            <Copy className="w-3 h-3" />
                            <span>Copia</span>
                          </>
                        )}
                      </button>
                      <button
                        onClick={() => handleExportMarkdown(msg)}
                        className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 hover:text-slate-700 dark:hover:text-slate-200 transition-colors flex items-center gap-1 text-[10px]"
                      >
                        <Download className="w-3 h-3" />
                        <span className="hidden sm:inline">Esporta</span>
                      </button>
                      <button
                        onClick={() => handleShare(msg)}
                        className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 hover:text-slate-700 dark:hover:text-slate-200 transition-colors flex items-center gap-1 text-[10px]"
                      >
                        <Share2 className="w-3 h-3" />
                        <span className="hidden sm:inline">Condividi</span>
                      </button>
                    </div>
                  </div>
                </div>
              )}
            </div>
          </div>
        ))}

        {loading && activeSteps.length > 0 && (
          <div className="max-w-[92%] sm:max-w-[85%] rounded-2xl bg-blue-50/70 dark:bg-blue-950/30 border border-blue-200 dark:border-blue-900/60 p-3.5 shadow-xs">
            <button
              onClick={() => setIsAccordionOpen(!isAccordionOpen)}
              className="w-full flex items-center justify-between text-left text-xs font-bold text-blue-900 dark:text-blue-200"
            >
              <div className="flex items-center gap-2">
                <div className="w-2.5 h-2.5 rounded-full bg-blue-500 animate-ping" />
                <span>AI Reasoning & Multi-Tool Pipeline ({activeSteps.length} passi)</span>
              </div>
              {isAccordionOpen ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
            </button>
            {isAccordionOpen && (
              <div className="mt-2.5 space-y-1.5 text-xs text-blue-800 dark:text-blue-300 pl-4 border-l-2 border-blue-400">
                {activeSteps.map((s, idx) => (
                  <div key={idx} className="flex items-center gap-2 animate-fadeIn">
                    <CheckCircle2 className="w-3.5 h-3.5 text-blue-600 dark:text-blue-400 shrink-0" />
                    <span>{s.message}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {showScrollBottomBtn && (
          <button
            type="button"
            onClick={() => scrollToBottom(true)}
            className="sticky bottom-2 left-1/2 -translate-x-1/2 px-3.5 py-1.5 rounded-full bg-slate-900/90 hover:bg-slate-900 text-white dark:bg-white/95 dark:text-slate-900 text-xs font-bold shadow-lg transition-all flex items-center gap-1.5 backdrop-blur-xs z-10 mx-auto"
          >
            <span>↓ Torna in basso</span>
          </button>
        )}

        <div ref={messagesEndRef} />
      </div>

      {/* Input Bar */}
      <div className="pt-2 shrink-0 border-t border-slate-200 dark:border-slate-800">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            handleSend();
          }}
          className="relative flex items-center"
        >
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Simula impatto di una riforma, verifica teorie, somma coalizioni o chiedi proiezioni AI sondaggi..."
            disabled={loading}
            className="w-full pl-4 pr-28 py-3 rounded-2xl bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-700 text-xs sm:text-sm text-slate-900 dark:text-white placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-blue-500 shadow-xs disabled:opacity-50"
          />
          {loading ? (
            <button
              type="button"
              onClick={handleStopStreaming}
              className="absolute right-2 px-3.5 py-1.5 rounded-xl bg-rose-600 hover:bg-rose-700 text-white font-semibold text-xs flex items-center gap-1.5 transition-colors shadow-xs"
            >
              <Square className="w-3 h-3 fill-current" />
              <span>Stop</span>
            </button>
          ) : (
            <button
              type="submit"
              disabled={!input.trim()}
              className="absolute right-2 px-3.5 py-1.5 rounded-xl bg-blue-600 hover:bg-blue-700 disabled:bg-slate-300 dark:disabled:bg-slate-800 text-white font-semibold text-xs flex items-center gap-1.5 transition-colors shadow-xs"
            >
              <span>Invia</span>
              <Send className="w-3.5 h-3.5" />
            </button>
          )}
        </form>
        <div className="mt-1.5 flex items-center justify-between text-[10px] text-slate-400 px-1">
          <span>Doppia Verifica: Art. 81 Cost. / MEF + Veridicità ISTAT / IPCC • 12 Istituti Sondaggi</span>
          <span>Premere Invio per inviare</span>
        </div>
      </div>
    </div>
  );
}
