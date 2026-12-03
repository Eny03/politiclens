"""
Programmatic Declaration Reformulator (PoliticLens AI v2).

Transforms raw political news, interviews, social statements, talk-show quotes,
and parliamentary press releases into structured, neutral, institutional
"Dichiarazioni Programmatiche" (as if written inside an official party manifesto),
while preserving traceable provenance back to the original news/declaration.
"""

import re
from typing import Dict, Any, List, Optional
from app.ai.llm_provider import llm_provider


JOURNALISTIC_PREFIX_PATTERNS = [
    r"^(?:[A-ZÀ-Ý][a-zà-ÿ']+(?:\s+[A-ZÀ-Ý][a-zà-ÿ']+){0,2})\s*[:\-–—]\s*[«\"'“]?",
    r"^(?:il\s+leader\s+d[ie]\s+[\w\s']+?|la\s+premier|il\s+ministro|la\s+segretaria|il\s+segretario)\s+(?:rilancia|annuncia|propone|chiede|attacca|avverte|spiega|dichiara)\s*[:,\-–—]?\s*",
    r"^(?:intervista|retroscena|focus|analisi|diretta|video|oggi)\s*[:\-–—]\s*",
]

TARGET_POPULATION_PATTERNS = [
    (r"\b(?:lavoratori\s+dipendenti|dipendenti|redditi\s+medio[- ]bassi|ceto\s+medio)\b", "Lavoratori dipendenti e ceto medio"),
    (r"\b(?:partite\s+iva|autonomi|liberi\s+professionisti|artigiani|commercianti)\b", "Lavoratori autonomi, professionisti e partite IVA"),
    (r"\b(?:pmi|piccole\s+e\s+medie\s+imprese|imprese|aziende|industria|manifattura)\b", "Imprese, PMI e filiere produttive nazionali"),
    (r"\b(?:pensionati|pensioni|over\s*65|over\s*70|anziani|usuranti|gravosi)\b", "Pensionati e lavoratori prossimi all'uscita previdenziale"),
    (r"\b(?:giovani|under\s*30|under\s*35|studenti|neolaureati|universitari)\b", "Giovani, studenti e neo-occupati"),
    (r"\b(?:famiglie|natalit[àa]|figli|asili\s+nido|genitori|madri)\b", "Famiglie e nuclei con figli a carico"),
    (r"\b(?:medici|infermieri|pazienti|ospedali|ssn|sanit[àa])\b", "Cittadini utenti del SSN e personale sanitario"),
    (r"\b(?:docenti|insegnanti|scuole|ricercatori|scuola)\b", "Personale scolastico, docenti, ricercatori e studenti"),
    (r"\b(?:migranti|stranieri|minori\s+stranieri|richiedenti\s+asilo|cittadinanza)\b", "Cittadini stranieri, minori residenti e gestione flussi"),
    (r"\b(?:mezzogiorno|sud|isole|sicilia|sardegna|regioni|enti\s+locali|comuni)\b", "Enti territoriali, Regioni e cittadini del Mezzogiorno"),
    (r"\b(?:grandi\s+patrimoni|super\s*ricchi|banche|extraprofitti|multinazionali)\b", "Grandi patrimoni, istituti finanziari e grandi gruppi"),
]

INSTRUMENT_PATTERNS = [
    (r"\b(?:riforma\s+costituzionale|legge\s+costituzionale|referendum\s+costituzionale)\b", "Disegno di legge costituzionale (procedura aggravata ex art. 138 Cost.)"),
    (r"\b(?:referendum\s+abrogativo|abrogazione)\b", "Iniziativa referendaria abrogativa / atto di opposizione parlamentare"),
    (r"\b(?:legge\s+di\s+bilancio|manovra|emendamento)\b", "Emendamento o capitolo dedicato in Legge di Bilancio"),
    (r"\b(?:decreto\s+legge|d\.l\.|decreto\s+legislativo|d\.lgs\.|legge\s+delega)\b", "Provvedimento normativo primario / decreto attuativo"),
    (r"\b(?:ddl|disegno\s+di\s+legge|proposta\s+di\s+legge|a\.c\.|a\.s\.)\b", "Disegno di legge ordinario di iniziativa parlamentare"),
    (r"\b(?:piano\s+nazionale|piano\s+straordinario|pnrr|fsc|fondi\s+ue|eurobond|mes)\b", "Piano pluriennale d'investimento nazionale / cofinanziamento europeo"),
    (r"\b(?:opposizione|contrariet[àa]|blocco|stop|moratoria|no\s+secco)\b", "Mozione di opposizione e vincolo di indirizzo parlamentare"),
]

HORIZON_PATTERNS = [
    (r"\b(203[0-9]|204[0-9]|2050)\b", lambda m: f"Lungo periodo (target strategico entro il {m.group(1)})"),
    (r"\b(202[6-9])\b", lambda m: f"Breve-medio periodo (attuazione prevista entro il {m.group(1)})"),
    (r"\b(?:immediat[oa]|subito|180\s+giorni|trimestre|emergenz)\b", lambda _: "Breve periodo / intervento urgente"),
    (r"\b(?:strutturale|pluriennale|triennio|progressiv|a\s+regime)\b", lambda _: "Medio-lungo periodo (misura strutturale pluriennale)"),
]

REFORMULATOR_SYSTEM_PROMPT = """Sei il redattore istituzionale neutrale di PoliticLens AI.
Il tuo compito è trasformare notizie, interviste, dichiarazioni pubbliche o comunicati web di un partito italiano in una **Dichiarazione Programmatica** formale, rigorosa e neutrale, come se fosse redatta in un programma elettorale ufficiale.

REGOLE INDEROGABILI:
1. Rimuovi ogni tono giornalistico, polemica personale, attacco ad avversari o clickbait.
2. Enuncia con precisione l'impegno programmatico del partito: cosa intende fare/riformare/contrastare, con quale strumento, per quali destinatari e con quali numeri/parametri dichiarati.
3. Mantieni assoluta neutralità politica e fedeltà fattuale alla fonte (non inventare cifre non presenti nel testo).
4. Rispondi ESCLUSIVAMENTE con JSON valido:
{
  "titolo_programmatico": "Frase sintetica, formale e chiara in stile programma politico (45-160 caratteri)",
  "dichiarazione_programmatica": "Testo organico in 2-3 frasi in stile manifesto istituzionale (Obiettivo, Strumento attuativo, Destinatari e orizzonte)",
  "strumento_attuativo": "Es. Disegno di legge ordinario / Riforma costituzionale / Misura di Legge di Bilancio / Mozione di opposizione",
  "destinatari": "Platea principale interessata dalla misura",
  "orizzonte_temporale": "Breve / Medio / Lungo periodo",
  "parametri_chiave": ["lista di numeri/soglie citati, es. '9 euro/ora', '15% aliquota'"]
}"""


def extract_quantitative_parameters(text: str) -> List[str]:
    """Extracts concrete quantitative anchors (€, %, years, headcounts) from text."""
    if not text:
        return []
    found: List[str] = []
    patterns = [
        r"\b\d+(?:[.,]\d+)?\s*(?:miliardi|mld|milioni|mln)\s*(?:di\s*)?(?:€|euro)?\b",
        r"\b\d+(?:[.,]\d+)?\s*%(?:\s*del\s*pil)?\b",
        r"\b\d+(?:[.,]\d+)?\s*(?:euro|€)(?:\s*(?:lordi|netti)?\s*(?:l'ora|all'ora|mensili|annui))?\b",
        r"\b\d{1,3}(?:\.\d{3})+\s*(?:lavoratori|alloggi|medici|infermieri|persone|euro|€|firme|comunit[àa])\b",
        r"\b(?:entro\s+il\s+)?20[2-5]\d\b",
        r"\b\d+\s*(?:gw|ore|reattori|anni|giorni|scaglioni|aliquote)\b",
    ]
    seen = set()
    for pat in patterns:
        for m in re.finditer(pat, text, flags=re.IGNORECASE):
            val = re.sub(r"\s+", " ", m.group(0)).strip()
            key = val.lower()
            if key not in seen and len(val) >= 2:
                seen.add(key)
                found.append(val)
    return found[:6]


def clean_journalistic_framing(text: str) -> str:
    """Strips journalistic headlines, speaker attribution prefixes, and clickbait wrappers."""
    if not text:
        return ""
    cleaned = text.strip()
    for pat in JOURNALISTIC_PREFIX_PATTERNS:
        cleaned = re.sub(pat, "", cleaned, flags=re.IGNORECASE).strip()
    cleaned = re.sub(r"^[«\"'“\-\s]+|[»\"'”\s]+$", "", cleaned).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    if cleaned and cleaned[0].islower():
        cleaned = cleaned[0].upper() + cleaned[1:]
    return cleaned


def build_programmatic_declaration_deterministic(
    partito: str,
    macro_argomento: str,
    sintesi: str,
    tipo_azione: str = "Dichiarazione programmatica",
    raw_text: str = "",
    fonte_testata: Optional[str] = None,
    fonte_titolo: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Deterministically synthesizes an institutional Programmatic Declaration
    from a proposal synthesis + raw web/news context (0€ offline precision engine).
    """
    clean_title = clean_journalistic_framing(sintesi)
    combined = f"{clean_title} {raw_text or ''} {tipo_azione or ''}".strip()
    comb_low = combined.lower()

    # 1. Detect target population
    destinatari = "Cittadini, contribuenti e sistema socio-economico nazionale"
    for pat, label in TARGET_POPULATION_PATTERNS:
        if re.search(pat, comb_low):
            destinatari = label
            break

    # 2. Detect normative / institutional instrument
    strumento = "Indirizzo programmatico di riforma legislativa e regolatoria"
    if (tipo_azione or "").lower() == "opposizione":
        strumento = "Posizione di opposizione parlamentare, mozione di indirizzo o iniziativa abrogativa"
    elif "emendamento" in (tipo_azione or "").lower():
        strumento = "Emendamento parlamentare in sede di Commissione o Legge di Bilancio"
    else:
        for pat, label in INSTRUMENT_PATTERNS:
            if re.search(pat, comb_low):
                strumento = label
                break

    # 3. Detect temporal horizon
    orizzonte = "Medio periodo (orizzonte di legislatura / programmazione triennale)"
    for pat, fn in HORIZON_PATTERNS:
        m = re.search(pat, comb_low)
        if m:
            orizzonte = fn(m)
            break

    # 4. Extract quantitative parameters
    params = extract_quantitative_parameters(combined)

    # 5. Determine action framing verb (neutral manifesto tone)
    is_opp = (tipo_azione or "").lower() == "opposizione" or any(
        w in clean_title.lower() for w in ("contrarietà", "opposizione", "abrogazione", "stop ", "blocco ", "moratoria", "no a ")
    )
    if is_opp:
        stance_lead = (
            f"Nell'ambito del programma su {macro_argomento}, {partito} assume una posizione formale di contrasto e proposta alternativa: "
            f"{clean_title[0].lower() + clean_title[1:] if len(clean_title) > 1 else clean_title}."
        )
    elif "legge" in (tipo_azione or "").lower() or "ddl" in comb_low:
        stance_lead = (
            f"Nell'ambito della propria agenda su {macro_argomento}, {partito} promuove formalmente la seguente iniziativa normativa: "
            f"{clean_title[0].lower() + clean_title[1:] if len(clean_title) > 1 else clean_title}."
        )
    else:
        stance_lead = (
            f"Sul dossier {macro_argomento}, la linea programmatica rielaborata per {partito} impegna la forza politica su: "
            f"{clean_title[0].lower() + clean_title[1:] if len(clean_title) > 1 else clean_title}."
        )

    params_clause = (
        f" Parametri quantitativi rilevati: {', '.join(params[:4])}."
        if params
        else " I parametri operativi e le soglie attuative sono demandati al testo normativo o ai decreti applicativi."
    )
    source_clause = (
        f" Sintesi istituzionale distillata da fonti pubbliche ({fonte_testata or 'stampa e atti parlamentari'})."
    )

    dichiarazione_estesa = (
        f"{stance_lead} "
        f"Strumento attuativo: {strumento}. "
        f"Destinatari principali: {destinatari}. "
        f"Orizzonte: {orizzonte}.{params_clause}{source_clause}"
    )

    # Extract clean original snippet from raw_text if meaningful
    original_excerpt = ""
    if raw_text and len(raw_text.strip()) > 35:
        excerpt_clean = re.sub(r"\s+", " ", raw_text.strip())
        original_excerpt = excerpt_clean[:360] + ("..." if len(excerpt_clean) > 360 else "")
    elif fonte_titolo:
        original_excerpt = fonte_titolo.strip()

    return {
        "titolo_programmatico": clean_title,
        "dichiarazione_programmatica": dichiarazione_estesa,
        "strumento_attuativo": strumento,
        "destinatari": destinatari,
        "orizzonte_temporale": orizzonte,
        "parametri_chiave": params,
        "evidenza_originale": original_excerpt,
        "fonte_originale": fonte_testata or "Archivio Parlamentare / Stampa Nazionale",
    }


async def reformulate_as_programmatic_declaration(
    partito: str,
    macro_argomento: str,
    sintesi: str,
    tipo_azione: str = "Dichiarazione programmatica",
    raw_text: str = "",
    fonte_testata: Optional[str] = None,
    fonte_titolo: Optional[str] = None,
    use_llm: bool = True,
) -> Dict[str, Any]:
    """
    Hybrid AI Programmatic Reformulator:
    Uses structured LLM synthesis when an active LLM provider is available,
    with deterministic institutional NLP fallback guaranteeing 100% reliability offline.
    """
    base = build_programmatic_declaration_deterministic(
        partito=partito,
        macro_argomento=macro_argomento,
        sintesi=sintesi,
        tipo_azione=tipo_azione,
        raw_text=raw_text,
        fonte_testata=fonte_testata,
        fonte_titolo=fonte_titolo,
    )
    if not use_llm:
        return base

    provider_info = await llm_provider.get_active_provider_info()
    if provider_info.get("provider") == "deterministic":
        return base

    user_prompt = (
        f"Partito: {partito}\n"
        f"Macro-argomento: {macro_argomento}\n"
        f"Tipo azione: {tipo_azione}\n"
        f"Sintesi iniziale: {sintesi}\n"
        f"Titolo notizia/fonte: {fonte_titolo or 'N/D'} ({fonte_testata or 'Web'})\n"
        f"Testo grezzo/dichiarazione:\n{(raw_text or sintesi)[:2200]}\n\n"
        "Rielabora questa posizione come Dichiarazione Programmatica istituzionale e neutrale."
    )
    parsed, used_provider = await llm_provider.generate_structured_json(
        messages=[{"role": "user", "content": user_prompt}],
        system_prompt=REFORMULATOR_SYSTEM_PROMPT,
        required_keys=["titolo_programmatico", "dichiarazione_programmatica"],
        temperature=0.1,
    )
    if used_provider != "deterministic" and isinstance(parsed, dict):
        titolo = clean_journalistic_framing(str(parsed.get("titolo_programmatico") or base["titolo_programmatico"]))
        dich = str(parsed.get("dichiarazione_programmatica") or base["dichiarazione_programmatica"]).strip()
        if len(titolo) >= 25:
            base["titolo_programmatico"] = titolo
        if len(dich) >= 50:
            base["dichiarazione_programmatica"] = dich
        if parsed.get("strumento_attuativo"):
            base["strumento_attuativo"] = str(parsed["strumento_attuativo"]).strip()
        if parsed.get("destinatari"):
            base["destinatari"] = str(parsed["destinatari"]).strip()
        if parsed.get("orizzonte_temporale"):
            base["orizzonte_temporale"] = str(parsed["orizzonte_temporale"]).strip()
        if isinstance(parsed.get("parametri_chiave"), list) and parsed["parametri_chiave"]:
            base["parametri_chiave"] = [str(x).strip() for x in parsed["parametri_chiave"][:6] if str(x).strip()]
        base["reformulated_by"] = used_provider
    else:
        base["reformulated_by"] = "deterministic"

    return base
