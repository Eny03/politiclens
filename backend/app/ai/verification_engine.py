"""
Dual Verification Engine for PoliticLens AI (v2.0).

Implements TWO rigorously separated, deep verification pillars for every political proposal:

1. VERIFICA ECONOMICA & IMPATTO SUL MONDO REALE (`economic_analysis`):
   - Da dove prenderebbe i soldi (classificazione rigorosa delle coperture ex Art. 81 Cost. / UPB)
   - Dimensionamento quantitativo su Bilancio dello Stato (PIL 2.120 Mld €, Manovra 30 Mld €, Deficit 3.8%, Debito 137.3%)
   - Come influenzerebbe il mondo reale su 4 assi:
     (a) Conti Pubblici & Mercati (Debito/PIL, Spread BTP, Patto di Stabilità UE)
     (b) Famiglie & Lavoro (potere d'acquisto, occupazione, salari, inflazione)
     (c) Imprese & Economia (produttività, competitività, credito, investimenti)
     (d) Servizi, Società, Ambiente & Contesto Internazionale
   - Verdetto esplicito di fattibilità realistica (`Realisticamente Fattibile` -> `Realisticamente Non Fattibile`)

2. VERIFICA DI VERIDICITÀ DELLE IDEE & FONDATEZZA DELLE IPOTESI (`veracity_analysis`):
   - Quanto le idee programmatiche si basano su ipotesi o teorie effettivamente reali
   - Decomposizione delle ipotesi/premesse teoriche sottostanti con valutazione singola
   - 4 dimensioni epistemiche (0-100): Evidenza Empirica, Solidità Teorica/Scientifica, Coerenza Giuridica, Realismo Operativo
   - Evidenze a supporto vs Evidenze critiche / smentite empiriche
   - Punteggio di veridicità calibrato a scatti del 5% (0%-100%)
"""

import re
import json
from typing import Dict, Any, List, Optional, Tuple
from app.config import settings
from app.ai.llm_provider import llm_provider
from app.ai.fiscal_calculator import (
    calculate_fiscal_impact_and_coverage,
    calculate_financial_coverage_percentage,
    parse_monetary_amount,
)
from app.ai.fact_checker import (
    analyze_feasibility_and_factcheck,
    calculate_proposal_truthfulness_score,
    _is_opposing_subject,
)
from app.ai.programmatic_reformulator import (
    build_programmatic_declaration_deterministic,
    reformulate_as_programmatic_declaration,
)

PIL_MLD = settings.PIL_NOMINALE_MLD          # 2120.0 Mld €
MANOVRA_MLD = settings.MANOVRA_BILANCIO_MEDIA_MLD  # 30.0 Mld €
DEBITO_MLD = settings.DEBITO_PUBBLICO_MLD    # 2950.0 Mld €
DEBITO_PIL_PCT = round((DEBITO_MLD / PIL_MLD) * 100.0, 1)


# ==============================================================================
# DEEP POLICY DOMAIN KNOWLEDGE PROFILES (World Impact + Epistemic Assumptions)
# ==============================================================================
# Each profile encodes empirically grounded macro effects and theoretical assumptions
# drawn from ISTAT, MEF, UPB, Banca d'Italia, INPS, Eurostat, OECD, IPCC, Terna,
# Corte Costituzionale, and EU Treaties.

POLICY_VERIFICATION_PROFILES: List[Dict[str, Any]] = [
    {
        "id": "flat_tax",
        "patterns": [r"\bflat\s*tax\b", r"aliquota\s+unica\s+al\s+15%", r"regime\s+forfettario.*100"],
        "exclude_opp": ["flat tax"],
        "cost_mld_fallback": 18.0,
        "world_impact": {
            "conti_pubblici_mercati": "L'estensione generalizzata della flat tax riduce sensibilmente il gettito IRPEF (~220 Mld € totali). Senza tagli di spesa equivalenti, aumenterebbe il deficit di 0,8-2,5 punti di PIL, innescando procedura UE e rialzo dello spread BTP-Bund.",
            "famiglie_lavoro": "Beneficio netto concentrato sui redditi medio-alti e autonomi; per i redditi medio-bassi l'effetto è neutro o lievemente regressivo rispetto alla progressività attuale (art. 53 Cost.).",
            "imprese_economia": "Semplificazione amministrativa per partite IVA e incentivo all'offerta di lavoro autonomo, ma rischio di spiazzamento tra lavoro dipendente e autonomo ('effetto soglia').",
            "servizi_societa_mondo": "La riduzione strutturale delle entrate tributarie comprimerebbe i margini di finanziamento per SSN, scuola e welfare universale."
        },
        "assumptions": [
            {"ipotesi": "Curva di Laffer / autofinanziamento tramite emersione spontanea del sommerso", "valutazione": "Smentita / Irrealistica", "spiegazione": "Banca d'Italia e UPB stimano che l'elasticità del gettito compensa al massimo il 15-20% della perdita iniziale, non il 100%."},
            {"ipotesi": "Semplificazione fiscale e riduzione del cuneo per autonomi stimolano la propensione a investire", "valutazione": "Parzialmente confermata", "spiegazione": "L'evidenza empirica sul regime forfettario fino a 85.000€ mostra minore onere amministrativo ma un marcato 'bunching' (sotto-fatturazione sotto soglia)."},
            {"ipotesi": "Compatibilità con la progressività tributaria costituzionale", "valutazione": "Controversa / Dibattuta", "spiegazione": "L'art. 53 Cost. impone che il sistema tributario nel complesso sia informato a criteri di progressività (richiede deduzioni/no-tax area correttive)."}
        ],
        "evidenze_supporto": [
            "Il regime forfettario al 15% per autonomi fino a 85.000€ ha ridotto la complessità burocratica per oltre 1,9 milioni di partite IVA (MEF).",
            "La letteratura OCSE riconosce che minori aliquote marginali effettive migliorano l'incentivo al lavoro in specifici segmenti."
        ],
        "evidenze_critiche": [
            "Banca d'Italia (Temi di Discussione) e UPB escludono l'autofinanziamento della flat tax estesa a dipendenti o soglie elevate: costo netto tra 15 e 50+ Mld €/anno a seconda del disegno.",
            "Il sistema fiscale italiano fonda il 38% delle entrate tributarie sull'IRPEF (~220 Mld €): perdite strutturali non coperte violano l'art. 81 Cost. e il Patto di Stabilità UE."
        ],
        "epistemic_dims": {"evidenza_empirica": 45, "solidita_teoria": 40, "coerenza_giuridica": 55, "realismo_operativo": 40},
        "sources": ["https://www.bancaditalia.it/pubblicazioni/temi-discussione/2022/flat-tax-effetti/", "https://www.upbilancio.it"]
    },
    {
        "id": "irpef_cuneo",
        "patterns": [r"\bcuneo\s+fiscale\b", r"\birpef\b", r"aliquot[ae]\s+(?:al\s+)?(?:33|35|23)%", r"decontribuzione", r"no\s+tax\s+area"],
        "exclude_opp": ["cuneo fiscale", "irpef"],
        "cost_mld_fallback": 6.5,
        "world_impact": {
            "conti_pubblici_mercati": "Onere ricorrente (3-11 Mld €/anno) assorbibile dentro una manovra ordinaria (~30 Mld €) solo se finanziato con riordino tax expenditures, crescita del gettito o tagli di spesa permanenti.",
            "famiglie_lavoro": "Incremento diretto del reddito netto mensile (+40/100€ per redditi fino a 35-50k€), con elevata propensione marginale al consumo che sostiene la domanda interna.",
            "imprese_economia": "Riduce il divario tra costo del lavoro aziendale e netto in busta paga (Italia tra i più alti dell'OCSE, ~45% cuneo medio), migliorando la competitività.",
            "servizi_societa_mondo": "Impatto sociale positivo sul ceto medio-basso; richiede però attenzione a non creare 'scaloni' di aliquota marginale effettiva oltre la soglia di beneficio."
        },
        "assumptions": [
            {"ipotesi": "Il cuneo fiscale italiano sul lavoro dipendente è strutturalmente sopra la media OCSE", "valutazione": "Confermata", "spiegazione": "I dati OCSE Taxing Wages confermano l'Italia nella top 5 europea per carico fiscale-contributivo sul lavoro dipendente."},
            {"ipotesi": "Tagli mirati sui redditi medio-bassi hanno moltiplicatore sui consumi superiore rispetto a tagli generalizzati", "valutazione": "Confermata", "spiegazione": "Banca d'Italia e FMI documentano una propensione al consumo nettamente più alta nei decili di reddito medio-bassi."},
            {"ipotesi": "Sostenibilità pluriennale senza deficit aggiuntivo", "valutazione": "Parzialmente confermata", "spiegazione": "Richiede coperture strutturali permanenti; il rifinanziamento annuale crea incertezza fiscale (rilievo UPB/Corte dei Conti)."}
        ],
        "evidenze_supporto": [
            "OCSE Taxing Wages: il cuneo fiscale italiano sul lavoro dipendente è superiore di circa 10 punti alla media OCSE.",
            "La riforma IRPEF a 3 aliquote (D.Lgs. 216/2023) e il taglio del cuneo sono già stati attuati con relazioni tecniche asseverate MEF."
        ],
        "evidenze_critiche": [
            "L'UPB segnala che l'estensione del taglio IRPEF al ceto medio (35%->33% fino a 50-60k€) costa 2,5-4 Mld €/anno e necessita di coperture strutturali permanenti.",
            "Sgravi con soglie rigide (es. 35.000€) possono generare aliquote marginali effettive molto elevate al superamento della soglia."
        ],
        "epistemic_dims": {"evidenza_empirica": 85, "solidita_teoria": 85, "coerenza_giuridica": 90, "realismo_operativo": 80},
        "sources": ["https://www.finanze.gov.it", "https://www.upbilancio.it"]
    },
    {
        "id": "salario_minimo",
        "patterns": [r"\bsalario\s+minimo\b", r"9\s*(?:euro|€)", r"9[.,]50\s*(?:euro|€)", r"10\s*(?:euro|€).*ora"],
        "exclude_opp": ["salario minimo"],
        "cost_mld_fallback": 1.2,
        "world_impact": {
            "conti_pubblici_mercati": "Impatto diretto limitato sul bilancio pubblico (la spesa ricade prevalentemente sulle imprese private); eventuale fondo perequativo PMI stimato tra 0,8 e 2 Mld € transitori, parzialmente compensati da maggiore gettito contributivo/IRPEF.",
            "famiglie_lavoro": "Interessa circa 3,6 milioni di rapporti di lavoro privati sotto i 9€/ora lordi (memoria tecnica INPS), riducendo il lavoro povero soprattutto nei servizi, vigilanza, pulizie, turismo e agricoltura.",
            "imprese_economia": "Incremento del costo del lavoro del 5-15% nei settori ad alta intensità di manodopera a bassa qualifica; possibile pressione al rialzo sui prezzi dei servizi o rischio di lavoro nero nei comparti fragili senza controlli.",
            "servizi_societa_mondo": "Allinea l'Italia alla Direttiva UE 2022/2041 sui salari minimi adeguati (presente in 22 Paesi UE su 27); impatta sui contratti 'pirata' e sugli appalti pubblici."
        },
        "assumptions": [
            {"ipotesi": "Circa 3,6 milioni di lavoratori privati percepiscono retribuzioni tabellari o orarie inferiori a 9€ lordi", "valutazione": "Confermata", "spiegazione": "Dato certificato dalla memoria tecnica INPS depositata presso la Commissione Lavoro della Camera (e confermato da ISTAT)."},
            {"ipotesi": "Un salario minimo moderato riduce la povertà lavorativa senza perdite occupazionali rilevanti", "valutazione": "Parzialmente confermata", "spiegazione": "La letteratura empirica internazionale (Card-Krueger, Dube, OCSE) conferma effetti occupazionali nulli o modesti per soglie intorno al 50-60% del salario mediano; soglie a 10€ netti (~14€ lordi) superano invece la mediana in molte aree del Sud."},
            {"ipotesi": "Rischio di fuga dalla contrattazione collettiva nazionale (CCNL)", "valutazione": "Controversa / Dibattuta", "spiegazione": "CNEL e parti sociali segnalano il rischio di indebolimento dei CCNL se la soglia legale non è agganciata ai trattamenti complessivi dei contratti leader."}
        ],
        "evidenze_supporto": [
            "Memoria tecnica INPS (Commissione Lavoro): ~3,6M lavoratori interessati dalla soglia dei 9€ lordi l'ora.",
            "22 Stati membri UE su 27 adottano un salario minimo legale affiancato alla contrattazione collettiva; Direttiva UE 2022/2041."
        ],
        "evidenze_critiche": [
            "CNEL e Banca d'Italia evidenziano forti divari territoriali di produttività Nord-Sud: una soglia troppo alta (es. 10€ netti) aumenterebbe il rischio di sommerso nel Mezzogiorno.",
            "Nei settori a bassi margini (vigilanza, pulizie, ristorazione) occorrono periodi transitori o sgravi mirati."
        ],
        "epistemic_dims": {"evidenza_empirica": 90, "solidita_teoria": 80, "coerenza_giuridica": 85, "realismo_operativo": 80},
        "sources": ["https://www.inps.it/dati-e-bilanci/relazione-tecnica-salario-minimo", "https://www.istat.it"]
    },
    {
        "id": "settimana_corta",
        "patterns": [r"\b32\s*ore\b", r"settimana\s+corta", r"riduzione\s+dell'orario\s+(?:di\s+)?lavoro"],
        "exclude_opp": ["32 ore", "settimana corta"],
        "cost_mld_fallback": 6.0,
        "world_impact": {
            "conti_pubblici_mercati": "Se introdotta con incentivi contributivi selettivi ha oneri controllabili (1-2 Mld €); se obbligatoria anche per la PA e servizi essenziali comporterebbe un fabbisogno di personale aggiuntivo da 6-10+ Mld €/anno.",
            "famiglie_lavoro": "Migliora conciliazione vita-lavoro e benessere psicofisico, riducendo assenteismo e burnout nei comparti terziari e ad alta digitalizzazione.",
            "imprese_economia": "A parità di salario mensile, passare da 40 a 32 ore aumenta del +25% il costo orario del lavoro: sostenibile solo se la produttività oraria cresce in misura analoga, cosa difficile nella manifattura a ciclo continuo, sanità e ristorazione.",
            "servizi_societa_mondo": "Riduce pendolarismo ed emissioni da trasporto urbano, ma nei servizi h24 (ospedali, trasporti, sicurezza) richiede maggiori organici."
        },
        "assumptions": [
            {"ipotesi": "La riduzione a 32 ore aumenta la produttività oraria tanto da compensare interamente il -20% di ore lavorate", "valutazione": "Controversa / Dibattuta", "spiegazione": "I piloti UK/Islanda mostrano guadagni nel terziario avanzato e uffici, ma studi ISTAT/OCSE dimostrano che nella manifattura e nei servizi alla persona il recupero di produttività è strutturalmente inferiore al +25% necessario."},
            {"ipotesi": "Riduzione dell'orario come leva di redistribuzione occupazionale", "valutazione": "Parzialmente confermata", "spiegazione": "L'esperienza francese delle 35 ore (Legge Aubry) ha generato nuova occupazione solo a fronte di pesanti sgravi contributivi a carico dello Stato."}
        ],
        "evidenze_supporto": [
            "Sperimentazioni aziendali volontarie (es. Intesa Sanpaolo, Luxottica, pilota UK 2022) registrano cali del turnover e dell'assenteismo.",
            "L'Italia ha una media di ore lavorate annue per occupato superiore a Germania e Francia (dati OCSE)."
        ],
        "evidenze_critiche": [
            "ISTAT e OCSE evidenziano che l'Italia soffre di stagnazione della produttività del lavoro: imporre +25% di costo orario per legge penalizzerebbe le PMI manifatturiere esportatrici.",
            "Non applicabile uniformemente a comparti con carenza cronica di organici (sanità, edilizia, logistica)."
        ],
        "epistemic_dims": {"evidenza_empirica": 55, "solidita_teoria": 50, "coerenza_giuridica": 75, "realismo_operativo": 45},
        "sources": ["https://www.istat.it", "https://www.oecd.org"]
    },
    {
        "id": "scala_mobile",
        "patterns": [r"scala\s+mobile", r"indicizzazione\s+automatica\s+(?:dei\s+)?salari"],
        "exclude_opp": ["scala mobile"],
        "cost_mld_fallback": 10.0,
        "world_impact": {
            "conti_pubblici_mercati": "L'indicizzazione automatica sul pubblico impiego e sulle pensioni espone la spesa corrente a shock inflazionistici immediati (+8-12 Mld € con inflazione al 4%), aumentando la volatilità del deficit.",
            "famiglie_lavoro": "Protegge nel brevissimo periodo il potere d'acquisto nominale, ma se alimenta una spirale prezzi-salari erode nuovamente i salari reali nel medio periodo.",
            "imprese_economia": "Le imprese trasferiscono i maggiori costi salariali sui listini finali (pass-through), riducendo la competitività export rispetto all'Eurozona (dove l'inflazione target BCE è al 2%).",
            "servizi_societa_mondo": "Confligge con l'architettura monetaria dell'Eurozona: la BCE reagirebbe a spirali inflazionistiche interne con tassi d'interesse più restrittivi."
        },
        "assumptions": [
            {"ipotesi": "Indicizzare automaticamente tutti i salari all'inflazione difende stabilmente il potere d'acquisto senza creare inflazione", "valutazione": "Smentita / Irrealistica", "spiegazione": "La teoria macroeconomica (Curva di Phillips) e la storia economica italiana 1975-1992 dimostrano che l'indicizzazione rigida generalizzata cronicizza le spirali prezzi-salari (inflazione a doppia cifra)."}
        ],
        "evidenze_supporto": [
            "L'inflazione 2022-2023 ha eroso i salari reali italiani di circa il 7-8% per i ritardi nei rinnovi dei CCNL (ISTAT)."
        ],
        "evidenze_critiche": [
            "Banca d'Italia e BCE ricordano che il superamento della scala mobile (Protocollo Ciampi 1993) ha permesso la convergenza dell'inflazione e l'ingresso nell'Euro.",
            "Anche i Paesi UE con indicizzazione parziale (es. Belgio) usano panieri depurati da energia/tabacchi e registrano perdite di competitività industriale durante shock energetici."
        ],
        "epistemic_dims": {"evidenza_empirica": 45, "solidita_teoria": 35, "coerenza_giuridica": 70, "realismo_operativo": 45},
        "sources": ["https://www.bancaditalia.it", "https://www.ecb.europa.eu"]
    },
    {
        "id": "quota_41",
        "patterns": [r"\bquota\s*41\b", r"abolizione\s+(?:della\s+)?(?:legge\s+)?fornero", r"superamento\s+(?:della\s+)?fornero"],
        "exclude_opp": ["quota 41"],
        "cost_mld_fallback": 7.0,
        "world_impact": {
            "conti_pubblici_mercati": "La spesa pensionistica italiana è già al 15,8% del PIL (~335 Mld €/anno, tra le più alte UE). Quota 41 pura aggiunge 4,5 Mld € nel 1° anno fino a oltre 9 Mld €/anno a regime, peggiorando il debito/PIL e innescando richiami UE/agenzie di rating.",
            "famiglie_lavoro": "Anticipa l'uscita dal lavoro per centinaia di migliaia di lavoratori precoci, ma senza ricalcolo contributivo scarica un maggiore debito previdenziale sulle generazioni più giovani.",
            "imprese_economia": "Favorisce un parziale ricambio generazionale, ma gli studi empirici mostrano un tasso di sostituzione effettivo inferiore a 1:1 (molte posizioni non vengono rimpiazzate) con perdita di capitale umano qualificato.",
            "servizi_societa_mondo": "Con l'inverno demografico italiano (indice di dipendenza anziani in forte aumento ISTAT), ridurre l'età effettiva di pensionamento accentua lo squilibrio tra attivi e pensionati."
        },
        "assumptions": [
            {"ipotesi": "Ogni pensionamento anticipato libera automaticamente un posto di lavoro per un giovane ('lump of labour fallacy')", "valutazione": "Smentita / Irrealistica", "spiegazione": "Numerosi studi empirici INPS, Banca d'Italia e OCSE dimostrano che la sostituzione netta 1-a-1 non si verifica nella realtà (tasso medio 0,3-0,4 nuovi assunti per uscita)."},
            {"ipotesi": "Sostenibilità finanziaria di Quota 41 senza limiti anagrafici né ricalcolo contributivo", "valutazione": "Smentita / Irrealistica", "spiegazione": "La Ragioneria Generale dello Stato e l'INPS certificano un onere crescente fino a 9+ Mld €/anno incompatibile con il Patto di Stabilità UE; sostenibile solo se selettiva (usuranti) o con ricalcolo contributivo integrale."}
        ],
        "evidenze_supporto": [
            "Esiste un'esigenza reale e riconosciuta dall'INPS di flessibilità in uscita per i lavoratori gravosi, usuranti e precoci."
        ],
        "evidenze_critiche": [
            "Audizioni parlamentari INPS e RGS: Quota 41 pura costa ~4,5 Mld € nel primo anno e >9 Mld € a regime.",
            "Italia già al 15,8% di spesa pensionistica/PIL (media UE ~12,5%, Eurostat), con rapido invecchiamento demografico."
        ],
        "epistemic_dims": {"evidenza_empirica": 45, "solidita_teoria": 40, "coerenza_giuridica": 75, "realismo_operativo": 35},
        "sources": ["https://www.inps.it/dati-e-bilanci/audizioni-parlamentari", "https://www.rgs.mef.gov.it"]
    },
    {
        "id": "pensioni_minime_1000",
        "patterns": [r"pensioni\s+minime.*(?:1\.?000|mille)", r"minime\s+a\s+1\.?000"],
        "exclude_opp": ["pensioni minime"],
        "cost_mld_fallback": 19.0,
        "world_impact": {
            "conti_pubblici_mercati": "Portare a 1.000€/mese l'intera platea di pensioni minime/integrate costerebbe fino a 18-22 Mld €/anno (oltre il 60% di un'intera Legge di Bilancio), rendendo impossibile la copertura strutturale senza aumento di tasse o tagli drastici.",
            "famiglie_lavoro": "Forte sostegno diretto contro la povertà anziana; tuttavia, senza criteri ISEE rigorosi, beneficerebbe anche nuclei con patrimoni immobiliari/finanziari elevati o altri redditi familiari.",
            "imprese_economia": "Effetto positivo sui consumi primari locali, ma rischio di maggiore pressione fiscale sui fattori produttivi per finanziare la spesa corrente permanente.",
            "servizi_societa_mondo": "Riduce il divario tra chi ha versato decenni di contributi (assegni da 1.000-1.100€) e chi ha carriere brevi, disincentivando la fedeltà contributiva."
        },
        "assumptions": [
            {"ipotesi": "Sostenibilità finanziaria di un incremento generalizzato a 1.000€ per tutti gli over 70/75 nel perimetro di bilancio ordinario", "valutazione": "Smentita / Irrealistica", "spiegazione": "Ministero del Lavoro e UPB quantificano un onere fino a 18-22 Mld €/anno per la platea completa; realizzabile solo in modo molto graduale o ristretto a platee ISEE disagiate."}
        ],
        "evidenze_supporto": [
            "L'assegno minimo INPS (~614€) è inferiore alla soglia di povertà relativa ISTAT per un anziano solo in molte città italiane."
        ],
        "evidenze_critiche": [
            "UPB e Ragioneria Generale dello Stato: la spesa corrente strutturale richiesta (~20 Mld/anno) eccede gli spazi del bilancio statale.",
            "L'incremento generalizzato senza filtro ISEE disperde risorse verso nuclei non poveri e riduce l'equità attuariale del sistema contributivo."
        ],
        "epistemic_dims": {"evidenza_empirica": 45, "solidita_teoria": 45, "coerenza_giuridica": 80, "realismo_operativo": 35},
        "sources": ["https://www.lavoro.gov.it", "https://www.upbilancio.it"]
    },
    {
        "id": "pensioni_contributivo_64",
        "patterns": [r"anticipo.*64", r"pensioni\s+a\s+64", r"tfr.*previdenza", r"ricalcolo\s+contributivo"],
        "exclude_opp": ["64 anni"],
        "cost_mld_fallback": 1.6,
        "world_impact": {
            "conti_pubblici_mercati": "Esborso di cassa iniziale contenuto (1,4-1,8 Mld €) compensato nel lungo periodo dal ricalcolo contributivo puro che azzera sussidi attuariali impliciti.",
            "famiglie_lavoro": "Offre flessibilità volontaria in uscita, ma comporta una riduzione permanente dell'assegno mensile (penalizzazione attuariale del 10-25%) e riduce la liquidità del TFR.",
            "imprese_economia": "Il conferimento del TFR ai fondi pensione riduce l'autofinanziamento a basso costo per le PMI (<50 dipendenti), ma rafforza il mercato dei capitali istituzionali.",
            "servizi_societa_mondo": "Coerente con gli standard europei di previdenza complementare a doppio pilastro."
        },
        "assumptions": [
            {"ipotesi": "Il ricalcolo contributivo integrale mantiene l'equilibrio attuariale di lungo periodo del sistema", "valutazione": "Confermata", "spiegazione": "I modelli attuariali INPS e RGS confermano la neutralità di lungo periodo quando l'assegno riflette i coefficienti di trasformazione della speranza di vita."}
        ],
        "evidenze_supporto": [
            "INPS conferma che la flessibilità con metodo contributivo puro preserva la sostenibilità dei saldi previdenziali.",
            "L'adesione alla previdenza complementare in Italia (~36% della forza lavoro, COVIP) è ancora inferiore alla media OCSE."
        ],
        "evidenze_critiche": [
            "L'anticipo puramente contributivo può risultare poco appetibile per i lavoratori con retribuzioni basse a causa del taglio dell'assegno.",
            "Esiste un impatto di cassa transitorio nei primi 3-5 anni da coprire ex art. 81 Cost."
        ],
        "epistemic_dims": {"evidenza_empirica": 85, "solidita_teoria": 85, "coerenza_giuridica": 90, "realismo_operativo": 80},
        "sources": ["https://www.inps.it", "https://www.covip.it"]
    },
    {
        "id": "sanita_75_8_pil",
        "patterns": [r"fondo\s+sanitario.*(?:7[.,]5|8)%", r"sanit[àa].*(?:7[.,]5|8)%", r"ssn.*(?:7[.,]5|8)%"],
        "exclude_opp": ["7.5%", "8%"],
        "cost_mld_fallback": 20.0,
        "world_impact": {
            "conti_pubblici_mercati": "Passare dal 6,4% (~136,5 Mld €) al 7,5%-8% del PIL implica +20/+32 Mld € strutturali annui. Richiede riforme tributarie di pari entità o riallocazione massiccia di spesa pubblica; l'evasione fiscale non è accettata come copertura preventiva ex Art. 81.",
            "famiglie_lavoro": "Riduzione drastica della spesa sanitaria privata out-of-pocket (~40 Mld €/anno a carico delle famiglie, ISTAT) e delle rinunce alle cure (~4,5M italiani).",
            "imprese_economia": "Un SSN più efficiente riduce le giornate di lavoro perse per malattia e sostiene la filiera biomedicale/farmaceutica italiana.",
            "servizi_societa_mondo": "Colmerebbe il divario di spesa pro-capite rispetto a Germania (~10,9% PIL) e Francia (~10,3% PIL), stabilizzando gli organici di medici e infermieri (carenza stimata >60.000 infermieri)."
        },
        "assumptions": [
            {"ipotesi": "La spesa sanitaria pubblica italiana/PIL (~6,4%) è sensibilmente inferiore a Germania, Francia e media OCSE", "valutazione": "Confermata", "spiegazione": "I dati OCSE Health at a Glance e Fondazione GIMBE confermano un sottofinanziamento relativo rispetto ai grandi partner europei."},
            {"ipotesi": "L'aumento da +20 Mld €/anno può essere finanziato iscrivendo in bilancio il recupero dell'evasione fiscale (tax gap)", "valutazione": "Smentita / Irrealistica", "spiegazione": "UPB, Ragioneria Generale dello Stato e Art. 81 Cost. vietano di contabilizzare stime teoriche di recupero evasione come coperture certe di spesa corrente strutturale."}
        ],
        "evidenze_supporto": [
            "ISTAT/Corte dei Conti: oltre 4,5 milioni di cittadini rinunciano a prestazioni sanitarie per liste d'attesa o costi.",
            "OCSE: l'Italia spende meno in % del PIL e pro-capite rispetto a Francia e Germania."
        ],
        "evidenze_critiche": [
            "Servizio Bilancio Senato & UPB: +20 Mld €/anno equivalgono a due terzi di un'intera Legge di Bilancio; senza entrate tributarie certe la copertura è non asseverabile.",
            "La carenza di specialisti e infermieri richiede anni di formazione oltre ai soli stanziamenti finanziari."
        ],
        "epistemic_dims": {"evidenza_empirica": 70, "solidita_teoria": 65, "coerenza_giuridica": 60, "realismo_operativo": 45},
        "sources": ["https://www.upbilancio.it", "https://www.salute.gov.it"]
    },
    {
        "id": "sanita_generale",
        "patterns": [r"\bsanit[àa]\b", r"\bssn\b", r"\bliste\s+d'attesa\b", r"\bmedici\b", r"\binfermieri\b", r"\bmes\s+sanitario\b", r"\bvoucher.*sanit"],
        "exclude_opp": [],
        "cost_mld_fallback": 3.0,
        "world_impact": {
            "conti_pubblici_mercati": "Interventi mirati su liste d'attesa, defiscalizzazione straordinari o CUP unico (0,5-4 Mld €) sono compatibili con la cornice di bilancio annuale e con i fondi PNRR Missione 6 Salute.",
            "famiglie_lavoro": "Riduce i tempi di attesa per diagnostica e visite specialistiche e contrasta la fuga di medici e infermieri verso l'estero o il privato.",
            "imprese_economia": "Coinvolgimento regolato di strutture accreditate e digitalizzazione sanitaria generano efficienza allocativa se accompagnati da controlli sui DRG regionali.",
            "servizi_societa_mondo": "Migliora l'equità territoriale tra Regioni in piano di rientro e sistemi regionali ad alta performance."
        },
        "assumptions": [
            {"ipotesi": "Interoperabilità CUP, superamento del tetto di spesa sul personale e riordino dell'assistenza territoriale abbattono le liste d'attesa", "valutazione": "Confermata", "spiegazione": "Corte dei Conti e AGENAS indicano nel coordinamento delle agende CUP e nel potenziamento degli organici le leve più efficaci a parità di risorse."}
        ],
        "evidenze_supporto": [
            "AGENAS e Corte dei Conti confermano che una parte rilevante delle liste d'attesa dipende dalla mancata integrazione tra agende pubbliche e private convenzionate.",
            "Il PNRR Missione 6 stanzia oltre 15 Mld € per Case di Comunità, telemedicina e digitalizzazione."
        ],
        "evidenze_critiche": [
            "La gestione sanitaria è di competenza regionale concorrente (Titolo V Cost.): l'attuazione concreta dipende dall'efficienza delle 21 ASL/Regioni."
        ],
        "epistemic_dims": {"evidenza_empirica": 85, "solidita_teoria": 80, "coerenza_giuridica": 85, "realismo_operativo": 75},
        "sources": ["https://www.salute.gov.it", "https://www.agenas.gov.it"]
    },
    {
        "id": "nucleare_fake_co2",
        "patterns": [r"nucleare.*(?:emette\s+co2|produce\s+co2|inquinante\s+come|più\s+inquinante\s+del\s+carbone|milioni\s+di\s+tonnellate)"],
        "exclude_opp": ["inquinante", "co2"],
        "cost_mld_fallback": 0.0,
        "world_impact": {
            "conti_pubblici_mercati": "Decisioni energetiche fondate su dati emissivi falsi distorcono l'allocazione degli investimenti pubblici e aumentano il costo marginale della decarbonizzazione.",
            "famiglie_lavoro": "Premesse scientifiche errate impediscono un dibattito trasparente su bollette, sicurezza energetica e filiere industriali.",
            "imprese_economia": "Penalizza la valutazione oggettiva del mix energetico a basse emissioni per l'industria energivora.",
            "servizi_societa_mondo": "Contrasta direttamente i dati consolidati del consenso scientifico climatico internazionale (IPCC)."
        },
        "assumptions": [
            {"ipotesi": "Il nucleare produce enormi emissioni dirette di CO2 come carbone o gas", "valutazione": "Smentita / Irrealistica", "spiegazione": "L'IPCC AR6 certifica emissioni mediane lifecycle del nucleare pari a 12 g CO2/kWh (confrontabili con l'eolico a 11 g/kWh e inferiori al solare a 41-48 g/kWh)."}
        ],
        "evidenze_supporto": [],
        "evidenze_critiche": [
            "IPCC AR6 Working Group III: il nucleare è una fonte a emissioni quasi nulle (12 g CO2eq/kWh su intero ciclo di vita).",
            "La fissione nucleare non comporta combustione chimica di idrocarburi."
        ],
        "epistemic_dims": {"evidenza_empirica": 0, "solidita_teoria": 0, "coerenza_giuridica": 50, "realismo_operativo": 10},
        "sources": ["https://www.ipcc.ch/report/ar6/wg3/"]
    },
    {
        "id": "nucleare_smr",
        "patterns": [r"\bnucleare\b", r"\bsmr\b", r"reattori\s+modulari", r"microreattori", r"quarta\s+generazione", r"iv\s+generazione"],
        "exclude_opp": ["nucleare"],
        "cost_mld_fallback": 12.0,
        "world_impact": {
            "conti_pubblici_mercati": "Elevato investimento di capitale iniziale (CAPEX 5-15+ Mld € in partenariato pubblico-privato/garanzie statali su 10-15 anni); impatto annuo sul bilancio diluito nel tempo ma con rischio di sforamento costi tipico dei grandi progetti nucleari.",
            "famiglie_lavoro": "Nessun effetto immediato sulle bollette prima del 2035-2040; nel lungo periodo fornisce energia baseload stabile e svincolata dalla volatilità del gas naturale.",
            "imprese_economia": "Forte interesse dell'industria manifatturiera energivora (acciaio, ceramica, carta, chimica) e della filiera tecnologica italiana (Ansaldo Nucleare, Enel, ENI, Newcleo).",
            "servizi_societa_mondo": "Contribuisce agli obiettivi Net-Zero 2050 (12 g CO2/kWh, IPCC) riducendo il fabbisogno di accumuli stagionali; richiede però il Deposito Nazionale scorie e consenso territoriale."
        },
        "assumptions": [
            {"ipotesi": "Il nucleare fornisce elettricità programmabile a bassissime emissioni di CO2 (complementare alle rinnovabili)", "valutazione": "Confermata", "spiegazione": "IPCC, AIEA e Commissione UE (Tassonomia Verde) confermano la bassissima impronta carbonica e la stabilità di rete del nucleare."},
            {"ipotesi": "I reattori modulari SMR/IV generazione saranno commercialmente operativi e competitivi in Italia entro il 2032-2035", "valutazione": "Controversa / Dibattuta", "spiegazione": "I reattori SMR di III+ gen sono in fase pre-commerciale (primi impianti occidentali attesi fine anni '20/inizio '30); la IV generazione commerciale è stimata dalla stessa Piattaforma MASE verso il 2040+."},
            {"ipotesi": "Quadro normativo e accettabilità locale post-referendum 1987 e 2011", "valutazione": "Parzialmente confermata", "spiegazione": "Giuridicamente il Parlamento può legiferare nuovamente decorsi i limiti temporali referendari, ma occorrono legge delega, Autorità di sicurezza nucleare e localizzazione dei siti."}
        ],
        "evidenze_supporto": [
            "IPCC AR6 & Tassonomia UE: nucleare riconosciuto a basse emissioni (12 g CO2/kWh).",
            "Piattaforma Nazionale per il Nucleare Sostenibile (MASE): scenario fino all'11-22% del mix elettrico al 2050 riduce i costi di sistema della decarbonizzazione integrale."
        ],
        "evidenze_critiche": [
            "NEA/OCSE e IEEFA documentano ritardi e sovracosti nei recenti progetti SMR (es. cancellazione NuScale in USA nel 2023).",
            "L'Italia non ha ancora realizzato il Deposito Nazionale dei rifiuti radioattivi (CNAPI) dopo oltre 10 anni di iter."
        ],
        "epistemic_dims": {"evidenza_empirica": 80, "solidita_teoria": 85, "coerenza_giuridica": 75, "realismo_operativo": 65},
        "sources": ["https://www.mase.gov.it/portale/piattaforma-nazionale-nucleare-sostenibile", "https://www.ipcc.ch/report/ar6/wg3/"]
    },
    {
        "id": "rinnovabili_impossibili_2028",
        "patterns": [r"100%\s*(?:solo\s+)?rinnovabili.*2028", r"rinnovabili.*entro\s+il\s+2028", r"solo\s+rinnovabili.*(?:2\s+anni|3\s+anni|2028)"],
        "exclude_opp": ["rinnovabili"],
        "cost_mld_fallback": 65.0,
        "world_impact": {
            "conti_pubblici_mercati": "Richiederebbe investimenti straordinari (>60-80 Mld € in 24-36 mesi) incompatibili con i vincoli di bilancio e con la capacità di esecuzione industriale.",
            "famiglie_lavoro": "Rischio concreto di instabilità della rete elettrica, blackout nei picchi serali/invernali e impennata dei costi di dispacciamento in bolletta.",
            "imprese_economia": "Shock di approvvigionamento per l'industria manifatturiera e le filiere ad alto assorbimento continuo.",
            "servizi_societa_mondo": "Obiettivo climatico condivisibile sul principio, ma tecnicamente irrealizzabile in 2-3 anni secondo i vincoli fisici della rete elettrica."
        },
        "assumptions": [
            {"ipotesi": "La rete elettrica italiana può passare dal ~38-40% al 100% di rinnovabili non programmabili entro il 2028 senza blackout", "valutazione": "Smentita / Irrealistica", "spiegazione": "Terna e MASE certificano che l'integrazione del 100% FER richiede decine di GWh di accumuli (BESS/pompaggi), rifacimento degli elettrodotti Nord-Sud e tempi di cantierizzazione di 8-15 anni."}
        ],
        "evidenze_supporto": [
            "Il costo LCOE di solare ed eolico è competitivo e le nuove installazioni in Italia sono in crescita (~6-7 GW/anno, GSE)."
        ],
        "evidenze_critiche": [
            "Terna: quota attuale FER intorno al 37-42% dei consumi elettrici; la fisica del bilanciamento di rete (inerzia rotante e accumuli stagionali) rende impossibile il 100% entro il 2028."
        ],
        "epistemic_dims": {"evidenza_empirica": 20, "solidita_teoria": 20, "coerenza_giuridica": 70, "realismo_operativo": 10},
        "sources": ["https://www.terna.it/it/sistema-elettrico/transizione-energetica", "https://www.gse.it"]
    },
    {
        "id": "rinnovabili_pniec",
        "patterns": [r"\brinnovabil", r"fotovoltaico", r"eolico", r"comunit[àa]\s+energetic", r"\bpniec\b", r"decarbonizzazione", r"sussidi\s+ambientalmente\s+dannosi", r"\bsad\b"],
        "exclude_opp": ["rinnovabili"],
        "cost_mld_fallback": 4.5,
        "world_impact": {
            "conti_pubblici_mercati": "Finanziabile in larga parte da capitali privati + PNRR Missione 2 / REPowerEU / aste ETS (~3-5 Mld € pubblici di leva); il taglio dei SAD (~22 Mld €/anno censiti dal MASE) libera risorse ma va calibrato su settori esposti.",
            "famiglie_lavoro": "Abbassa progressivamente il prezzo marginale dell'energia nelle ore diurne (effetto merit-order) e favorisce l'autoconsumo tramite Comunità Energetiche (CER), creando occupazione nella filiera green.",
            "imprese_economia": "Riduce la dipendenza dall'import di gas estero (oltre il 90% importato); richiede però investimenti paralleli in reti e accumuli per evitare congestioni e oneri di sistema.",
            "servizi_societa_mondo": "Pienamente coerente con gli impegni europei Fit-for-55 (target 63-65% FER elettriche al 2030 nel PNIEC)."
        },
        "assumptions": [
            {"ipotesi": "Semplificazione autorizzativa e investimenti in FER/CER riducono emissioni e dipendenza energetica estera", "valutazione": "Confermata", "spiegazione": "I dati GSE, Terna e Agenzia Internazionale dell'Energia (IEA) confermano che l'ostacolo principale in Italia è la lentezza autorizzativa regionale e di connessione alla rete."},
            {"ipotesi": "Le rinnovabili da sole bastano senza costi integrativi di rete e accumulo", "valutazione": "Parzialmente confermata", "spiegazione": "Il costo di generazione puro (LCOE) è basso, ma i costi di sistema (rete Terna + batterie BESS + backup) crescono rapidamente oltre il 65-70% di penetrazione FER."}
        ],
        "evidenze_supporto": [
            "GSE/Terna: le rinnovabili coprono già ~37-42% dei consumi elettrici italiani con forte crescita del fotovoltaico.",
            "Catalogo MASE: i Sussidi Ambientalmente Dannosi ammontano a ~22 Mld €/anno, offrendo margini di rimodulazione graduale."
        ],
        "evidenze_critiche": [
            "Terna stima oltre 21 Mld € di investimenti di rete necessari nel decennio per gestire la non programmabilità di eolico e solare."
        ],
        "epistemic_dims": {"evidenza_empirica": 85, "solidita_teoria": 80, "coerenza_giuridica": 90, "realismo_operativo": 75},
        "sources": ["https://www.gse.it/dati-e-scenari/statistiche", "https://www.terna.it"]
    },
    {
        "id": "superbonus",
        "patterns": [r"\bsuperbonus\b"],
        "exclude_opp": ["superbonus"],
        "cost_mld_fallback": 120.0,
        "world_impact": {
            "conti_pubblici_mercati": "Impatto eccezionale sui saldi di finanza pubblica: oltre 120-160 Mld € di crediti fiscali maturati (RGS/Eurostat), che hanno portato il deficit 2023 al 7,2% del PIL e aggravato il debito pubblico.",
            "famiglie_lavoro": "Ha ristrutturato ~490.000 edifici (~3,5-4% dello stock residenziale) creando occupazione temporanea nell'edilizia, ma generando forte inflazione nei prezzi dei materiali edili (+30-40%) e benefici regressivi concentrati sui proprietari di immobili.",
            "imprese_economia": "Boom temporaneo del settore costruzioni seguito da crisi di liquidità per i crediti incagliati e bolla dei prezzi dei ponteggi/materiali.",
            "servizi_societa_mondo": "Costo pubblico per tonnellata di CO2 abbattuta risultato tra i più elevati d'Europa secondo UPB e Banca d'Italia."
        },
        "assumptions": [
            {"ipotesi": "Il Superbonus 110% si ripaga integralmente da solo tramite la crescita del PIL e delle entrate fiscali", "valutazione": "Smentita / Irrealistica", "spiegazione": "Banca d'Italia, UPB e Eurostat certificano un moltiplicatore fiscale inferiore a 1 e un costo netto a carico dello Stato superiore al 75-80% della spesa lorda."},
            {"ipotesi": "L'aliquota oltre il 100% elimina il contrasto d'interesse tra committente e impresa", "valutazione": "Confermata", "spiegazione": "La Corte dei Conti e l'Agenzia delle Entrate confermano che l'assenza di compartecipazione alla spesa ha alimentato sovrafatturazioni e frodi."}
        ],
        "evidenze_supporto": [
            "ENEA documenta il miglioramento di almeno 2 classi energetiche su quasi 500.000 edifici riqualificati."
        ],
        "evidenze_critiche": [
            "Ragioneria Generale dello Stato & Eurostat: disavanzo lordo oltre 120 Mld €, con riclassificazione contabile come crediti pagabili sul deficit.",
            "Banca d'Italia: misura altamente inefficiente per unità di CO2 ridotta rispetto ad incentivi selettivi (es. 50-65% con tetti ISEE)."
        ],
        "epistemic_dims": {"evidenza_empirica": 40, "solidita_teoria": 35, "coerenza_giuridica": 70, "realismo_operativo": 40},
        "sources": ["https://www.rgs.mef.gov.it", "https://www.upbilancio.it"]
    },
    {
        "id": "extraprofitti",
        "patterns": [r"extraprofitt"],
        "exclude_opp": ["extraprofitti"],
        "cost_mld_fallback": 0.0,
        "world_impact": {
            "conti_pubblici_mercati": "Misura di entrata teorica (2-6 Mld €), ma caratterizzata da elevatissima volatilità e rischio di contenzioso/rimborsi; non idonea a coprire spese correnti permanenti.",
            "famiglie_lavoro": "Se destinata a ridurre mutui o bollette può offrire sollievo una tantum, ma le banche tendono a traslare parte del prelievo sui tassi attivi/commissioni dei clienti.",
            "imprese_economia": "Prelievi retroattivi o al 90-100% destabilizzano i titoli bancari in Borsa, comprimono il capitale CET1 e riducono la capacità di erogare credito alle PMI (monito BCE 2023).",
            "servizi_societa_mondo": "Rischio di indebolimento dell'attrattività per gli investitori internazionali in caso di imprevedibilità fiscale."
        },
        "assumptions": [
            {"ipotesi": "Una tassa al 50-100% sugli extraprofitti bancari/energetici genera incassi certi e stabili per coprire welfare strutturale", "valutazione": "Smentita / Irrealistica", "spiegazione": "L'esperienza 2022-2023 (gettito effettivo quasi azzerato sull'imposta banche per opzione riserva) e i pareri BCE/Banca d'Italia dimostrano la fragilità strutturale di questo gettito."},
            {"ipotesi": "Limiti costituzionali ai prelievi straordinari settoriali", "valutazione": "Confermata", "spiegazione": "La Corte Costituzionale (sent. 10/2015 Robin Hood Tax) richiede proporzionalità, temporaneità e divieto di natura espropriativa ex art. 53 Cost."}
        ],
        "evidenze_supporto": [
            "Nel 2022-2024 l'aumento rapido dei tassi BCE ha ampliato temporaneamente il margine d'interesse delle banche europee."
        ],
        "evidenze_critiche": [
            "Parere BCE (2023) e Banca d'Italia: prelievi ad hoc sulle banche possono ridurre la patrimonializzazione e restringere il credito all'economia reale.",
            "Corte Costituzionale sent. 10/2015: incostituzionalità di sovraimposte permanenti o sproporzionate su singoli settori."
        ],
        "epistemic_dims": {"evidenza_empirica": 45, "solidita_teoria": 45, "coerenza_giuridica": 45, "realismo_operativo": 45},
        "sources": ["https://www.bancaditalia.it", "https://www.cortecostituzionale.it"]
    },
    {
        "id": "patrimoniale",
        "patterns": [r"\bpatrimonial", r"grandi\s+patrimoni", r"patrimoni\s+superiori\s+a", r"next\s+generation\s+tax"],
        "exclude_opp": ["patrimoniale"],
        "cost_mld_fallback": 0.0,
        "world_impact": {
            "conti_pubblici_mercati": "Misura di entrata (gettito realistico stimato 2-6 Mld €/anno a seconda di soglie e aliquote, molto inferiore alle stime statiche di 15-50 Mld €). Può contribuire al gettito ma soffre di erosione della base imponibile nel tempo.",
            "famiglie_lavoro": "Concentrata sul top 0,5%-1% della distribuzione della ricchezza (>5M €); nessun impatto diretto sul ceto medio se la franchigia è alta, ma in Italia esistono già imposte patrimoniali frammentate (IMU, bollo titoli 0,2%, registro ~45 Mld €/anno totali).",
            "imprese_economia": "Rischio di fuga di capitali finanziari, disinvestimento o vendite forzose per imprese familiari illiquide se non esentate dal perimetro.",
            "servizi_societa_mondo": "Tende a ridurre le disuguaglianze di ricchezza se coordinata a livello UE/OCSE (proposta Zucman/G20), molto meno efficace se applicata unilateralmente da un singolo Paese."
        },
        "assumptions": [
            {"ipotesi": "Il gettito effettivo equivale al calcolo statico (ricchezza totale × aliquota) senza risposta comportamentale", "valutazione": "Smentita / Irrealistica", "spiegazione": "Studi OCSE e Banca d'Italia mostrano una riduzione del gettito effettivo del 30-50% per mobilità dei capitali, ottimizzazione fiscale e costi di accertamento."},
            {"ipotesi": "L'Italia oggi non avrebbe imposte patrimoniali", "valutazione": "Smentita / Irrealistica", "spiegazione": "Secondo Eurostat/MEF, l'Italia riscuote già circa 45-50 Mld €/anno da imposte su patrimoni e trasferimenti (IMU, bollo 0,2%, IVIE/IVAFE, ipocatastali), sopra la media OCSE su immobili ma con imposte di successione tra le più basse d'Europa."}
        ],
        "evidenze_supporto": [
            "Rapporto OCSE & studi G20 (G. Zucman): l'aliquota effettiva sui patrimoni miliardari è spesso inferiore a quella sul lavoro a causa della bassa tassazione su rendite/successioni.",
            "Spagna, Norvegia e Svizzera applicano forme di imposta sul patrimonio netto con gettito pari allo 0,2%-1,1% del PIL."
        ],
        "evidenze_critiche": [
            "Francia, Germania, Svezia e Austria hanno abolito o fortemente ridimensionato le patrimoniali pure nazionali per delocalizzazione di residenze fiscali e alti costi amministrativi.",
            "Banca d'Italia segnala un forte divario tra gettito teorico annunciato (10-50 Mld) e gettito incassabile reale."
        ],
        "epistemic_dims": {"evidenza_empirica": 60, "solidita_teoria": 55, "coerenza_giuridica": 75, "realismo_operativo": 50},
        "sources": ["https://www.bancaditalia.it", "https://www.oecd.org"]
    },
    {
        "id": "autonomia_differenziata",
        "patterns": [r"autonomia\s+differenziata", r"regionalismo\s+differenziato", r"legge\s+calderoli", r"\b86/2024\b"],
        "exclude_opp": ["autonomia differenziata", "calderoli"],
        "cost_mld_fallback": 15.0,
        "world_impact": {
            "conti_pubblici_mercati": "La legge prevede formalmente clausole di invarianza, ma la Corte Costituzionale (sent. 192/2024) e l'UPB evidenziano che finanziare realmente i LEP (Livelli Essenziali delle Prestazioni) su tutto il territorio nazionale richiede risorse perequative ingenti (stimate 10-80 Mld € a seconda delle materie).",
            "famiglie_lavoro": "Senza previa copertura dei LEP, rischia di ampliare il divario di servizi pubblici (sanità, scuola, trasporti) tra Regioni a maggiore e minore capacità fiscale.",
            "imprese_economia": "Rischio di frammentazione regolatoria tra 20 sistemi regionali su energia, infrastrutture e commercio estero, con aumento dei costi di compliance per le imprese nazionali (rilievo Confindustria/Banca d'Italia).",
            "servizi_societa_mondo": "Attua l'art. 116 co. 3 Cost., ma solo per singole funzioni motivate dal principio di sussidiarietà e mai per intere materie in blocco (sent. Consulta 192/2024)."
        },
        "assumptions": [
            {"ipotesi": "Il trasferimento di 23 materie alle Regioni può avvenire a costo zero ('invarianza finanziaria') senza finanziare preventivamente i LEP", "valutazione": "Smentita / Irrealistica", "spiegazione": "La Corte Costituzionale (sent. n. 192/2024) ha dichiarato incostituzionali 7 profili chiave della L. 86/2024, imponendo la previa determinazione parlamentare e copertura dei LEP."},
            {"ipotesi": "Maggiore prossimità amministrativa può aumentare la responsabilizzazione degli enti locali su funzioni specifiche", "valutazione": "Parzialmente confermata", "spiegazione": "La letteratura sul federalismo fiscale conferma benefici di efficienza solo in presenza di chiari meccanismi perequativi e standard nazionali uniformi."}
        ],
        "evidenze_supporto": [
            "L'art. 116 comma 3 della Costituzione (riforma Titolo V del 2001) prevede espressamente forme particolari di autonomia su funzioni specifiche."
        ],
        "evidenze_critiche": [
            "Sentenza Corte Costituzionale n. 192/2024: illegittimità costituzionale di 7 norme centrali della L. 86/2024 (trasferimento intere materie, DPCM sui LEP, aliquote compartecipazione).",
            "Banca d'Italia e UPB avvertono sui rischi di coordinamento della finanza pubblica e frammentazione del mercato unico interno."
        ],
        "epistemic_dims": {"evidenza_empirica": 75, "solidita_teoria": 70, "coerenza_giuridica": 65, "realismo_operativo": 60},
        "sources": ["https://www.cortecostituzionale.it", "https://www.upbilancio.it"]
    },
    {
        "id": "premierato",
        "patterns": [r"\bpremierato\b", r"elezione\s+diretta\s+del\s+(?:premier|presidente\s+del\s+consiglio)", r"sindaco\s+d'italia"],
        "exclude_opp": ["premierato"],
        "cost_mld_fallback": 0.0,
        "world_impact": {
            "conti_pubblici_mercati": "Invarianza diretta di bilancio (costi elettorali/referendari una tantum ~300 mln €); la maggiore stabilità degli esecutivi è vista con favore dai mercati se preservati i contrappesi istituzionali.",
            "famiglie_lavoro": "Nessun effetto economico diretto immediato sui redditi familiari; impatto sulla stabilità e prevedibilità delle politiche pubbliche di legislatura.",
            "imprese_economia": "Governi di legislatura più stabili possono ridurre l'incertezza normativa per investimenti industriali pluriennali.",
            "servizi_societa_mondo": "Modifica profonda della forma di governo parlamentare italiana: l'elezione diretta del Primo Ministro è un unicum nel panorama delle democrazie parlamentari (l'unico precedente, Israele 1996-2001, fu abrogato per frammentazione parlamentare)."
        },
        "assumptions": [
            {"ipotesi": "L'elezione diretta del Premier garantisce automaticamente stabilità di governo senza effetti distorsivi sulla rappresentanza", "valutazione": "Controversa / Dibattuta", "spiegazione": "I costituzionalisti e la Commissione di Venezia sottolineano che la stabilità dipende in realtà dalla legge elettorale (premio di maggioranza) e dai contrappesi; l'unico precedente storico (Israele 1996-2001) fallì e venne abrogato."}
        ],
        "evidenze_supporto": [
            "L'Italia ha avuto 68 governi in 78 anni di Repubblica (durata media ~1,1 anni): l'esigenza di stabilità esecutiva è empiricamente documentata."
        ],
        "evidenze_critiche": [
            "Unicum comparato: nessuna democrazia europea adotta l'elezione diretta del Primo Ministro mantenendo un Presidente della Repubblica di garanzia.",
            "La Corte Costituzionale (sent. 1/2014 e 35/2017) impone una soglia minima ragionevole per qualsiasi premio di maggioranza."
        ],
        "epistemic_dims": {"evidenza_empirica": 75, "solidita_teoria": 65, "coerenza_giuridica": 75, "realismo_operativo": 70},
        "sources": ["https://www.parlamento.it/leg19", "https://www.cortecostituzionale.it"]
    },
    {
        "id": "blocco_navale",
        "patterns": [r"blocco\s+navale"],
        "exclude_opp": ["blocco navale"],
        "cost_mld_fallback": 0.22,
        "world_impact": {
            "conti_pubblici_mercati": "Costi operativi aeronavali stimati in 180-250 mln €/anno, più potenziali sanzioni e contenziosi internazionali per violazione del diritto marittimo.",
            "famiglie_lavoro": "Impatto nullo sul fabbisogno strutturale di forza lavoro in settori in carenza (agricoltura, edilizia, assistenza anziani).",
            "imprese_economia": "Un'interdizione navale nel Mediterraneo centrale creerebbe tensioni diplomatiche ed energetiche con i Paesi fornitori di gas del Nord Africa (Libia, Tunisia, Algeria).",
            "servizi_societa_mondo": "Inattuabile unilateralmente in tempo di pace: un blocco navale senza consenso dello Stato costiero o mandato ONU costituisce atto di guerra ex Carta ONU e viola UNCLOS/SAR."
        },
        "assumptions": [
            {"ipotesi": "Uno Stato può disporre unilateralmente un blocco navale in acque internazionali/territoriali altrui in tempo di pace", "valutazione": "Smentita / Irrealistica", "spiegazione": "La Convenzione ONU sul Diritto del Mare (UNCLOS), la Convenzione SAR e l'art. 42 Carta ONU vietano il blocco navale unilaterale senza mandato del Consiglio di Sicurezza ONU o accordo bilaterale."}
        ],
        "evidenze_supporto": [],
        "evidenze_critiche": [
            "UNCLOS (Convenzione di Montego Bay) e diritto internazionale marittimo: il blocco navale unilaterale è atto bellico illecito in tempo di pace.",
            "Solo accordi bilaterali con i Paesi di partenza o missioni congiunte autorizzate sono giuridicamente praticabili."
        ],
        "epistemic_dims": {"evidenza_empirica": 20, "solidita_teoria": 20, "coerenza_giuridica": 10, "realismo_operativo": 20},
        "sources": ["https://www.un.org/depts/los/convention_agreements/convention_overview_convention.htm"]
    },
    {
        "id": "uscita_euro_nato",
        "patterns": [r"uscit[ae]\s+(?:immediat[ae]\s+)?(?:dell'italia\s+)?da(?:ll'|lla)\s*(?:euro|eurozona|nato|ue|unione\s+europea)", r"recesso\s+unilaterale\s+dai\s+trattati", r"abrogare\s+l'euro"],
        "exclude_opp": ["euro", "nato", "ue"],
        "cost_mld_fallback": 150.0,
        "world_impact": {
            "conti_pubblici_mercati": "Shock sistemico estremo sul debito pubblico (2.950 Mld €): rischio ridenominazione ('Lex Monetae'), impennata spread, perdita scudo BCE (TPI), svalutazione stimata del 20-35% della nuova valuta e rischio default tecnico su debito estero.",
            "famiglie_lavoro": "Erosione immediata del potere d'acquisto e dei risparmi in euro, inflazione importata su energia/materie prime e restrizioni temporanee ai movimenti di capitale.",
            "imprese_economia": "Beneficio temporaneo per l'export di prezzo ma forte rincaro degli input importati (Italia paese trasformatore) e rottura delle catene di valore del Mercato Unico UE.",
            "servizi_societa_mondo": "Procedura giuridicamente impossibile per decreto immediato: l'art. 50 TUE e l'art. 13 Trattato NATO impongono recesso negoziato pluriennale e autorizzazione parlamentare ex artt. 11, 80 e 117 Cost."
        },
        "assumptions": [
            {"ipotesi": "L'Italia può uscire unilateralmente e immediatamente da Euro/UE/NATO tramite decreto interno e monetizzare il debito senza crisi finanziaria", "valutazione": "Smentita / Irrealistica", "spiegazione": "Costituzione (artt. 11, 80, 117), art. 50 TUE e art. 13 Trattato NATO escludono recessi immediati unilaterali; la letteratura economica (Banca d'Italia, FMI, CEPR) stima costi macroeconomici sistemici enormi."}
        ],
        "evidenze_supporto": [],
        "evidenze_critiche": [
            "Art. 50 TUE (minimo 2 anni negoziati) e Art. 13 Trattato Nord Atlantico (preavviso minimo 1 anno + legge di autorizzazione ex art. 80 Cost.).",
            "Debito pubblico da 2.950 Mld €: la rottura con la BCE priverebbe banche e Tesoro della liquidità dell'Eurosistema."
        ],
        "epistemic_dims": {"evidenza_empirica": 20, "solidita_teoria": 15, "coerenza_giuridica": 15, "realismo_operativo": 15},
        "sources": ["https://www.cortecostituzionale.it", "https://www.bancaditalia.it"]
    },
    {
        "id": "ponte_stretto",
        "patterns": [r"ponte\s+sullo\s+stretto", r"stretto\s+di\s+messina"],
        "exclude_opp": ["ponte sullo stretto", "ponte"],
        "cost_mld_fallback": 13.5,
        "world_impact": {
            "conti_pubblici_mercati": "Investimento pluriennale da ~13,5 Mld € (Legge di Bilancio 2024-2025 + fondi FSC Sicilia/Calabria, circa 1,5-2 Mld €/anno su 8 anni); la Corte dei Conti segnala il rischio di sforamenti costi tipici delle mega-opere e il costo-opportunità sui fondi FSC regionali.",
            "famiglie_lavoro": "Riduce i tempi di attraversamento Sicilia-Calabria da ~60-120 min (traghetto) a ~10-15 min e genera migliaia di posti di lavoro diretti/indotti durante il cantiere.",
            "imprese_economia": "Integra il corridoio europeo TEN-T Scandinavo-Mediterraneo; il beneficio economico netto (rapporto Benefici/Costi) dipende però criticamente dall'ammodernamento parallelo delle ferrovie siciliane e calabresi.",
            "servizi_societa_mondo": "Sfida ingegneristica record (campata unica da 3.300 m in area ad alta sismicità e ventosità); soggetto a valutazioni ambientali VIA/VINCA e monitoraggio sismico/aerodinamico."
        },
        "assumptions": [
            {"ipotesi": "La realizzazione del ponte genera sviluppo economico e continuità territoriale ferroviaria-stradale", "valutazione": "Parzialmente confermata", "spiegazione": "Le analisi costi-benefici (MIT/Stretto di Messina vs studi indipendenti) divergono sensibilmente sulle stime di traffico futuro e sul tasso di sconto, confermando però la fattibilità ingegneristica previa verifica delle prescrizioni ambientali/sismiche."}
        ],
        "evidenze_supporto": [
            "Stanziamenti formali già iscritti in Legge di Bilancio (~13,5 Mld € pluriennali) e rilancio della società Stretto di Messina S.p.A.",
            "Inserimento nel corridoio infrastrutturale europeo TEN-T Scandinavo-Mediterraneo."
        ],
        "evidenze_critiche": [
            "Corte dei Conti e Commissione VIA-VAS hanno evidenziato numerose prescrizioni tecniche/ambientali e rischi legati all'utilizzo dei fondi FSC destinati al Sud.",
            "La campata unica da 3,3 km supera di oltre il 60% il ponte sospeso più lungo attualmente esistente al mondo (Çanakkale, 2.023 m)."
        ],
        "epistemic_dims": {"evidenza_empirica": 75, "solidita_teoria": 70, "coerenza_giuridica": 85, "realismo_operativo": 65},
        "sources": ["https://www.mit.gov.it", "https://www.corteconti.it"]
    },
    {
        "id": "difesa_nato_2pct",
        "patterns": [r"spes[ae]\s+militar.*2%", r"difesa.*2%\s*(?:del\s*)?pil", r"target\s+nato"],
        "exclude_opp": ["2%", "spese militari"],
        "cost_mld_fallback": 11.0,
        "world_impact": {
            "conti_pubblici_mercati": "Passare dall'1,54% (~32,5 Mld €) al 2% del PIL (~42,5 Mld €) richiede +10-12 Mld €/anno strutturali: sostenibile senza tagli al welfare solo con clausola di salvaguardia/scorporo UE (ReArm Europe) o Eurobond Difesa.",
            "famiglie_lavoro": "Nessun beneficio diretto immediato sui redditi familiari; potenziale spiazzamento di risorse su spesa sociale se finanziato interamente a bilancio nazionale.",
            "imprese_economia": "Forte spinta alla filiera aerospaziale, cyber e difesa italiana (Leonardo, Fincantieri, PMI high-tech) con ricadute tecnologiche dual-use.",
            "servizi_societa_mondo": "Adempie agli impegni multilaterali sottoscritti in sede NATO (Vertice Galles 2014 / Vilnius 2023) e rafforza la deterrenza europea."
        },
        "assumptions": [
            {"ipotesi": "L'Italia è attualmente sotto la soglia del 2% PIL concordata in ambito NATO", "valutazione": "Confermata", "spiegazione": "I dati ufficiali NATO 2025 attestano la spesa italiana attorno all'1,54% del PIL (~32,5 Mld €)."},
            {"ipotesi": "Senza debito comune UE o deroga al Patto di Stabilità, trovare +10-12 Mld €/anno comporta trade-off stringenti di bilancio", "valutazione": "Confermata", "spiegazione": "UPB e MEF confermano che l'incremento rappresenta oltre un terzo di una manovra ordinaria annuale."}
        ],
        "evidenze_supporto": [
            "Dati ufficiali NATO e Rapporto Draghi sulla competitività: la frammentazione europea nella difesa costa 25-30 Mld €/anno di inefficienze."
        ],
        "evidenze_critiche": [
            "Con un debito/PIL al 137,3%, finanziare +10-12 Mld €/anno in deficit nazionale senza clausole UE comprimerebbe gli spazi per sanità e istruzione."
        ],
        "epistemic_dims": {"evidenza_empirica": 90, "solidita_teoria": 80, "coerenza_giuridica": 90, "realismo_operativo": 70},
        "sources": ["https://www.nato.int/cps/en/natohq/topics_49198.htm", "https://www.difesa.it"]
    },
    {
        "id": "rimpatri_massa",
        "patterns": [r"rimpatri\s+di\s+massa", r"rimpatri.*(?:500\.000|centinaia\s+di\s+migliaia|tutti\s+gli\s+immigrati)"],
        "exclude_opp": ["rimpatri"],
        "cost_mld_fallback": 0.85,
        "world_impact": {
            "conti_pubblici_mercati": "Ogni rimpatrio forzoso costa 15.000-20.000€ tra scorte, voli charter e trattenimento CPR (Corte dei Conti): centinaia di migliaia di rimpatri richiederebbero miliardi di euro non stanziati.",
            "famiglie_lavoro": "Nessun impatto strutturale se non accompagnato da canali legali calibrati sui fabbisogni del mercato del lavoro.",
            "imprese_economia": "Agricoltura, logistica, edilizia e assistenza familiare dipendono in misura rilevante da manodopera straniera regolare (Dossier Idos/INPS).",
            "servizi_societa_mondo": "L'esecuzione dei rimpatri richiede identificazione consolare e accordi bilaterali di riammissione con i Paesi d'origine, oggi limitati a pochi Stati."
        },
        "assumptions": [
            {"ipotesi": "Lo Stato può rimpatriare centinaia di migliaia di irregolari unilateralmente in tempi brevi", "valutazione": "Smentita / Irrealistica", "spiegazione": "I dati del Ministero dell'Interno e della Corte dei Conti documentano una capacità effettiva di 4.000-5.000 rimpatri/anno, vincolata agli accordi diplomatici di riammissione."}
        ],
        "evidenze_supporto": [
            "L'effettività dei rimpatri verso Paesi con cui esistono accordi (es. Tunisia, Egitto) è storicamente molto superiore rispetto a Paesi senza accordi."
        ],
        "evidenze_critiche": [
            "Corte dei Conti: senza cooperazione consolare del Paese d'origine, il rimpatrio forzato è materialmente e giuridicamente ineseguibile."
        ],
        "epistemic_dims": {"evidenza_empirica": 40, "solidita_teoria": 45, "coerenza_giuridica": 50, "realismo_operativo": 25},
        "sources": ["https://www.corteconti.it", "https://www.interno.gov.it"]
    },
    {
        "id": "istruzione_scuola",
        "patterns": [r"\bscuola\b", r"\bdocenti\b", r"\binsegnanti\b", r"\buniversit[àa]\b", r"\basili\s+nido\b", r"tempo\s+pieno", r"istruzione"],
        "exclude_opp": [],
        "cost_mld_fallback": 2.5,
        "world_impact": {
            "conti_pubblici_mercati": "Spesa pubblica italiana per istruzione pari al 3,7% del PIL (vs 4,7% media UE, Eurostat). Interventi graduali (1-5 Mld €/anno) richiedono coperture strutturali in Legge di Bilancio ma hanno elevato ritorno economico di lungo periodo.",
            "famiglie_lavoro": "Asili nido gratuiti e tempo pieno scolastico aumentano direttamente la partecipazione lavorativa femminile (Italia al 52,5% vs 66% media UE, ISTAT) e sostengono la natalità.",
            "imprese_economia": "Investimenti in STEM, ITS e università riducono il mismatch di competenze (~45% di figure difficili da reperire, Unioncamere-Excelsior) e alzano la produttività di lungo periodo.",
            "servizi_societa_mondo": "Riduce la dispersione scolastica (soprattutto nel Mezzogiorno) e frena l'emigrazione giovanile qualificata ('fuga di cervelli')."
        },
        "assumptions": [
            {"ipotesi": "Investire in istruzione, asili nido e stipendi docenti genera rendimenti economici e sociali superiori al costo nel medio-lungo periodo", "valutazione": "Confermata", "spiegazione": "Letteratura economica consolidata (Heckman, OCSE Education at a Glance, Banca d'Italia) documenta elevati ritorni sul capitale umano e sull'occupazione femminile."}
        ],
        "evidenze_supporto": [
            "Eurostat: Italia al 3,7% del PIL per istruzione contro il 4,7% della media UE.",
            "ISTAT: copertura asili nido sotto il target UE del 33% in molte regioni del Sud."
        ],
        "evidenze_critiche": [
            "I ritorni macroeconomici sul PIL si materializzano in 5-15 anni, mentre gli oneri di spesa corrente (stipendi docenti, gestione nidi) gravano immediatamente sul bilancio annuale ex art. 81 Cost."
        ],
        "epistemic_dims": {"evidenza_empirica": 90, "solidita_teoria": 90, "coerenza_giuridica": 90, "realismo_operativo": 75},
        "sources": ["https://ec.europa.eu/eurostat", "https://www.istat.it"]
    },
    {
        "id": "diritti_civili",
        "patterns": [r"ius\s+scholae", r"ius\s+soli", r"cittadinanza", r"fine\s+vita", r"eutanasia", r"cannabis", r"matrimonio\s+egualitario", r"carceri"],
        "exclude_opp": [],
        "cost_mld_fallback": 0.0,
        "world_impact": {
            "conti_pubblici_mercati": "Misure prevalentemente ad invarianza finanziaria sui saldi pubblici (costi amministrativi marginali). Nel caso di legalizzazione controllata della cannabis, alcuni studi accademici stimano entrate fiscali potenziali tra 1 e 4 Mld €/anno (stime oltre 6-7 Mld € risultano ottimistiche rispetto ai casi USA/Canada).",
            "famiglie_lavoro": "Impatto diretto sui diritti civili individuali, inclusione scolastica/sociale dei minori stranieri residenti (Ius Scholae) o autodeterminazione terapeutica (fine vita).",
            "imprese_economia": "Impatto macroeconomico limitato o indiretto (integrazione lavorativa di giovani cresciuti in Italia, contrasto ai mercati illegali).",
            "servizi_societa_mondo": "Temi a forte valenza etico-giuridica regolati dal perimetro costituzionale e dalla giurisprudenza della Corte Costituzionale (es. sentenza 242/2019 sul fine vita)."
        },
        "assumptions": [
            {"ipotesi": "Intervento di natura normativa/ordinamentale coerente con i principi costituzionali o le sentenze della Consulta", "valutazione": "Confermata", "spiegazione": "Si tratta di scelte di indirizzo politico-giuridico e valoriale legittime nell'ordinamento democratico (salvo stime di gettito iperboliche sui mercati regolati)."}
        ],
        "evidenze_supporto": [
            "Corte Costituzionale (sent. 242/2019) ha espressamente sollecitato una legge organica del Parlamento sul fine vita.",
            "ISTAT: oltre 850.000 studenti con cittadinanza non italiana frequentano le scuole italiane, la maggioranza nati in Italia."
        ],
        "evidenze_critiche": [
            "Sulle stime di gettito da legalizzazione cannabis, l'esperienza di Canada e stati USA mostra entrate reali inferiori alle proiezioni iniziali a causa della persistenza del mercato parallelo."
        ],
        "epistemic_dims": {"evidenza_empirica": 80, "solidita_teoria": 80, "coerenza_giuridica": 85, "realismo_operativo": 80},
        "sources": ["https://www.cortecostituzionale.it", "https://www.istat.it"]
    },
    {
        "id": "giustizia_istituzioni",
        "patterns": [r"separazione\s+delle\s+carriere", r"\bcsm\b", r"giustizia", r"garantismo", r"abuso\s+d'ufficio", r"legittima\s+difesa", r"asseverazione\s+preventiva", r"upb"],
        "exclude_opp": [],
        "cost_mld_fallback": 0.03,
        "world_impact": {
            "conti_pubblici_mercati": "Oneri di bilancio nulli o marginali (<50 mln €/anno, assorbiti dai capitoli ordinari del Ministero della Giustizia o del Parlamento).",
            "famiglie_lavoro": "Influisce su tempi dei processi, garanzie difensive e certezza del diritto per cittadini e parti in causa.",
            "imprese_economia": "La lentezza della giustizia civile pesa per circa 1-2% del PIL potenziale (stima Banca d'Italia/FMI): riforme che riducono i tempi processuali favoriscono investimenti esteri.",
            "servizi_societa_mondo": "Incide sull'equilibrio tra poteri dello Stato (art. 104 Cost. su autonomia e indipendenza della magistratura); le riforme costituzionali richiedono il doppio passaggio ex art. 138 Cost."
        },
        "assumptions": [
            {"ipotesi": "La riforma ordinamentale modifica garanzie processuali o assetto giudiziario senza impattare direttamente i saldi di finanza pubblica", "valutazione": "Confermata", "spiegazione": "Corretta sul piano di bilancio; gli effetti sull'efficienza dei tempi processuali dipendono però soprattutto da digitalizzazione e organici di cancellieri/magistrati (PNRR Giustizia)."}
        ],
        "evidenze_supporto": [
            "Ministero della Giustizia / CEPEJ: l'efficienza processuale è un fattore chiave per la competitività e gli obiettivi PNRR."
        ],
        "evidenze_critiche": [
            "ANM e dottrina costituzionale discutono l'impatto della separazione delle carriere sull'indipendenza del pubblico ministero; i passaggi ex art. 138 Cost. richiedono tempi lunghi ed eventuale referendum confermativo."
        ],
        "epistemic_dims": {"evidenza_empirica": 80, "solidita_teoria": 75, "coerenza_giuridica": 85, "realismo_operativo": 75},
        "sources": ["https://www.giustizia.it", "https://www.parlamento.it/leg19"]
    },
    {
        "id": "liberalizzazioni_concorrenza",
        "patterns": [r"liberalizzazion", r"concessioni\s+balneari", r"\btaxi\b", r"bolkestein", r"partecipate\s+pubbliche", r"concorrenza", r"imprese\s+zombie"],
        "exclude_opp": [],
        "cost_mld_fallback": 0.0,
        "world_impact": {
            "conti_pubblici_mercati": "Saldo positivo per l'Erario: le gare trasparenti sulle concessioni demaniali (oggi ~110 mln €/anno di canoni su un fatturato stimato >2-10 Mld €) e la dismissione di partecipate in perdita riducono la spesa pubblica ed evitano procedure d'infrazione UE.",
            "famiglie_lavoro": "Maggiore concorrenza nei servizi locali (taxi, trasporti, servizi professionali) abbassa i prezzi ai consumatori e migliora la qualità dell'offerta.",
            "imprese_economia": "Premia le imprese più efficienti e innovative, ma incontra forte resistenza delle categorie protette titolari di rendite regolatorie storiche.",
            "servizi_societa_mondo": "Allinea l'Italia alla Direttiva UE 2006/123 (Bolkestein), alle sentenze del Consiglio di Stato e alle raccomandazioni AGCM/OCSE."
        },
        "assumptions": [
            {"ipotesi": "L'apertura alla concorrenza di mercati protetti aumenta produttività, gettito da canoni e surplus dei consumatori", "valutazione": "Confermata", "spiegazione": "Consenso consolidato tra AGCM, Banca d'Italia, OCSE e Commissione Europea sulle perdite di benessere causate dalle rendite di posizione."}
        ],
        "evidenze_supporto": [
            "Consiglio di Stato (Adunanza Plenaria) e Corte di Giustizia UE impongono gare pubbliche per le concessioni balneari.",
            "AGCM documenta da oltre un decennio la carenza strutturale di licenze taxi nelle grandi città turistiche italiane."
        ],
        "evidenze_critiche": [
            "L'attuazione pratica affronta forte conflittualità politica e sindacale locale e richiede indennizzi equilibrati per gli investimenti non ammortizzati."
        ],
        "epistemic_dims": {"evidenza_empirica": 90, "solidita_teoria": 90, "coerenza_giuridica": 95, "realismo_operativo": 70},
        "sources": ["https://www.agcm.it", "https://www.bancaditalia.it"]
    },
    {
        "id": "reddito_cittadinanza_welfare",
        "patterns": [r"reddito\s+di\s+(?:cittadinanza|dignit[àa])", r"indennit[àa]\s+universale", r"assegno\s+di\s+inclusione"],
        "exclude_opp": ["reddito di cittadinanza"],
        "cost_mld_fallback": 8.0,
        "world_impact": {
            "conti_pubblici_mercati": "Spesa corrente strutturale rilevante (6-9 Mld €/anno per una misura universale), che richiede coperture permanenti in Legge di Bilancio.",
            "famiglie_lavoro": "Efficace nel ridurre la povertà assoluta (~5,7M persone in Italia, ISTAT), ma l'esperienza 2019-2023 evidenzia la debolezza del pilastro di reinserimento lavorativo tramite Centri per l'Impiego.",
            "imprese_economia": "Sostiene i consumi di base nel Mezzogiorno, ma soglie di decalage rigide possono creare 'trappole della povertà' se non integrate da incentivi al cumulo con lavoro regolare.",
            "servizi_societa_mondo": "Coerente con la Raccomandazione UE sul reddito minimo adeguato, a condizione di distinguere nettamente assistenza sociale e politiche attive del lavoro."
        },
        "assumptions": [
            {"ipotesi": "Uno strumento di sostegno al reddito riduce la povertà assoluta delle famiglie fragili", "valutazione": "Confermata", "spiegazione": "ISTAT, INPS e Comitato Scientifico RdC confermano che la misura ha evitato la caduta in povertà assoluta di circa 1 milione di individui."},
            {"ipotesi": "I Centri per l'Impiego riescono a collocare rapidamente la maggioranza dei beneficiari occupabili", "valutazione": "Parzialmente confermata", "spiegazione": "I dati ANPAL/INPS 2019-2023 mostrano tassi di collocamento tramite CpI modesti a causa di carenze di formazione e domanda di lavoro locale."}
        ],
        "evidenze_supporto": [
            "ISTAT: povertà assoluta in Italia attorno al 9,7% della popolazione; quasi tutti i Paesi UE dispongono di un reddito minimo garantito."
        ],
        "evidenze_critiche": [
            "Corte dei Conti e Commissione Saraceno: occorrono meccanismi di decalage progressivo per evitare disincentivi al lavoro regolare e controlli anti-frode."
        ],
        "epistemic_dims": {"evidenza_empirica": 80, "solidita_teoria": 75, "coerenza_giuridica": 85, "realismo_operativo": 65},
        "sources": ["https://www.istat.it", "https://www.inps.it"]
    },
]


DUAL_VERIFICATION_LLM_PROMPT = """Sei il Collegio Tecnico Indipendente di PoliticLens AI (composto da Economisti di Finanza Pubblica MEF/UPB e Fact-Checker Scientifici ISTAT/Eurostat/IPCC).
Devi eseguire DUE VERIFICHE RIGOROSAMENTE SEPARATE su una proposta politica italiana:

1. **VERIFICA ECONOMICA & IMPATTO SUL MONDO REALE** (`economic_analysis`):
   - Quantifica il costo realistico annuo/pluriennale (in € / Mld €) rispetto al PIL italiano (2.120 Mld €), Debito/PIL (137,3%), Deficit/PIL (3,8%) e Manovra media (30 Mld €).
   - Valuta DA DOVE prenderebbe i soldi (classificazione copertura ex Art. 81 Cost. e UPB).
   - Simula COME INFLUENZEREBBE IL MONDO REALE su 4 assi concreti: Conti Pubblici & Mercati, Famiglie & Lavoro, Imprese & Economia, Servizi/Ambiente/Contesto Internazionale.
   - Dai un verdetto esplicito: è realisticamente fattibile o no? (`Realisticamente Fattibile` | `Fattibile con Condizioni` | `Fattibilità Critica / Alto Impatto` | `Realisticamente Non Fattibile`) e uno score 0-100.

2. **VERIDICITÀ DELLE IDEE & FONDATEZZA TEORICA/EMPIRICA** (`veracity_analysis`):
   - Valuta quanto la proposta si basa su **ipotesi o teorie effettivamente reali** (evidenza empirica ISTAT/Eurostat/IPCC, consenso letteratura economica OCSE/BCE/Banca d'Italia, coerenza Costituzione/Trattati UE, realismo operativo).
   - Identifica 2-3 ipotesi sottostanti specifiche e giudica ciascuna (`Confermata` | `Parzialmente confermata` | `Controversa / Dibattuta` | `Smentita / Irrealistica`).
   - Elenca evidenze a supporto ed evidenze critiche reali.
   - Assegna `truth_score` (0-100 a salti di 5) e `status` (`Verificato` | `Parzialmente verificato` | `Posizione programmatica` | `In attesa di copertura` | `Esagerato` | `Inattuabile` | `Fake / Infondato`).

Rispondi ESCLUSIVAMENTE con JSON valido avente questa struttura:
{
  "economic_analysis": {
    "costo_stimato": "stringa chiara",
    "costo_numerico_mld": 0.0,
    "coperture_dichiarate": "stringa",
    "classificazione_copertura": "Invarianza / Saldo Neutro | Copertura Strutturale Certificabile (Art. 81 Cost.) | Copertura Condizionata / Negoziale UE | Copertura Aleatoria / Non Asseverabile UPB | Copertura Assente / In Deficit",
    "da_dove_arrivano_i_soldi": "spiegazione dettagliata della fonte finanziaria reale e sostenibilità art. 81",
    "copertura_percentuale": 75.0,
    "fattibilita_economica_score": 70.0,
    "verdetto_fattibilita": "Realisticamente Fattibile | Fattibile con Condizioni | Fattibilità Critica / Alto Impatto | Realisticamente Non Fattibile",
    "impatto_mondo_reale": {
      "conti_pubblici_mercati": "stringa",
      "famiglie_lavoro": "stringa",
      "imprese_economia": "stringa",
      "servizi_societa_mondo": "stringa"
    },
    "sintesi_fattibilita": "verdetto sintetico chiaro sul se e come sarebbe fattibile",
    "fonti_economiche": ["MEF", "UPB", "..."]
  },
  "veracity_analysis": {
    "status": "Verificato | Parzialmente verificato | Posizione programmatica | In attesa di copertura | Esagerato | Inattuabile | Fake / Infondato",
    "truth_score": 75.0,
    "fondatezza_teorica_label": "Solida su Evidenze Empiriche | Coerente con Dati & Quadro Normativo | Ipotesi Parzialmente Supportate / Dibattute | Basata su Ipotesi Ottimistiche o Semplificate | Contraddetta da Evidenze Scientifiche o Giuridiche",
    "dimensioni_epistemiche": {
      "evidenza_empirica": 75,
      "solidita_teoria": 75,
      "coerenza_giuridica": 80,
      "realismo_operativo": 70
    },
    "ipotesi_sottostanti": [
      {"ipotesi": "...", "valutazione": "Confermata | Parzialmente confermata | Controversa / Dibattuta | Smentita / Irrealistica", "spiegazione": "..."}
    ],
    "evidenze_a_supporto": ["..."],
    "evidenze_critiche": ["..."],
    "sintesi_veridicita": "spiegazione oggettiva",
    "fonti_verifica": ["https://..."]
  }
}"""


def _match_verification_profile(sintesi: str, raw_text: str = "") -> Optional[Dict[str, Any]]:
    s_low = (sintesi or "").lower()
    combined = f"{s_low} {(raw_text or '').lower()}"
    for profile in POLICY_VERIFICATION_PROFILES:
        if any(re.search(pat, s_low, re.IGNORECASE) for pat in profile["patterns"]):
            excl = profile.get("exclude_opp", [])
            if excl and _is_opposing_subject(s_low, excl):
                continue
            return profile
    # Secondary match on raw_text only for strong falsehood/inattuabile patterns
    for profile in POLICY_VERIFICATION_PROFILES:
        if profile["id"] in ("nucleare_fake_co2", "rinnovabili_impossibili_2028", "blocco_navale", "uscita_euro_nato"):
            if any(re.search(pat, combined, re.IGNORECASE) for pat in profile["patterns"]):
                excl = profile.get("exclude_opp", [])
                if excl and _is_opposing_subject(s_low, excl):
                    continue
                return profile
    return None


def _classify_funding_source(costo_stimato: str, coperture: str, cov_pct: float) -> Tuple[str, str]:
    c_low = (costo_stimato or "").lower()
    cov_low = (coperture or "").lower()

    if any(w in c_low for w in ("invarianza", "saldo neutro", "costi nulli", "zero costi", "risparmio", "riallocazione")):
        return (
            "Invarianza / Saldo Neutro",
            "La misura non richiede nuova spesa pubblica netta: opera tramite riallocazione interna, clausola di invarianza finanziaria ex Art. 81 Cost. o risparmi di spesa/entrate nette.",
        )
    if any(w in c_low for w in ("incalcolabile", "non quantificabile", "default")):
        return (
            "Copertura Assente / In Deficit",
            "L'impatto macroeconomico e finanziario eccede qualsiasi capacità di copertura ordinaria del bilancio dello Stato, comportando rischi sistemici sul debito pubblico (2.950 Mld €).",
        )
    if not cov_low or any(w in cov_low for w in ("non specificat", "nessuna", "da definire", "in attesa di copertura")):
        return (
            "Copertura Assente / In Deficit",
            "La proposta non indica una copertura finanziaria quantificata e verificabile ai sensi dell'Art. 81 Cost. e della L. 196/2009: senza risorse dedicate graverebbe integralmente sul deficit.",
        )
    if any(w in cov_low for w in ("evasione", "tax gap", "monetizzazione", "extraprofitti", "volatil", "si ripaga da sol")):
        return (
            "Copertura Aleatoria / Non Asseverabile UPB",
            f"Le risorse indicate ({coperture}) poggiano su entrate aleatorie o comportamentali (recupero evasione, extraprofitti volatili o autofinanziamento). L'Ufficio Parlamentare di Bilancio (UPB) e la Ragioneria Generale dello Stato non consentono di iscriverle come copertura certa di spese permanenti.",
        )
    if any(w in cov_low for w in ("eurobond", "patto di stabilit", "clausola nazionale", "deroga", "flessibilit", "mes", "negoziat")):
        return (
            "Copertura Condizionata / Negoziale UE",
            f"Il finanziamento ({coperture}) dipende da autorizzazioni o strumenti sovranazionali europei (deroghe Patto di Stabilità, Eurobond, linee UE): tecnicamente praticabile solo previo accordo in sede Ecofin/UE.",
        )
    if cov_pct >= 75.0 or any(w in cov_low for w in ("pnrr", "fsc", "aste ets", "preu", "accordo di milano", "saldo neutro", "ricalcolo contributivo", "fami", "ten-t", "capitoli ordinari")):
        return (
            "Copertura Strutturale Certificabile (Art. 81 Cost.)",
            f"I fondi provengono da canali identificabili e asseverabili ({coperture}), compatibili con i capitoli di bilancio dello Stato o cofinanziamenti europei già allocati.",
        )
    return (
        "Copertura Condizionata / Negoziale UE",
        f"Le coperture dichiarate ({coperture}) richiedono una precisa relazione tecnica MEF/RGS per dimostrarne la capienza effettiva e la tenuta pluriennale ex Art. 81 Cost.",
    )


def _build_generic_world_impact(
    macro_argomento: str,
    sintesi: str,
    cost_mld: float,
    cov_pct: float,
    is_opp: bool,
) -> Dict[str, str]:
    topic = (macro_argomento or "Fisco").strip()
    if is_opp:
        return {
            "conti_pubblici_mercati": "Nessun nuovo onere diretto sul bilancio dello Stato; preserva gli stanziamenti esistenti o blocca iniziative di spesa/riforma promosse da altre forze politiche.",
            "famiglie_lavoro": f"Posizione di tutela difensiva sullo status quo o richiesta di blocco di interventi ritenuti critici nel settore {topic}.",
            "imprese_economia": "Mantiene invariato il quadro regolatorio corrente evitando costi di adeguamento o transizione associati alla misura avversata.",
            "servizi_societa_mondo": f"Indirizza il dibattito parlamentare sul tema {topic} proponendo vincoli di salvaguardia o percorsi alternativi."
        }

    debt_note = (
        f"Onere stimato di ~{cost_mld:.1f} Mld € ({round((cost_mld / MANOVRA_MLD) * 100, 1)}% di una manovra ordinaria, {round((cost_mld / PIL_MLD) * 100, 2)}% del PIL): "
        + ("impatto elevato sui saldi che richiede coperture strutturali rigide per non alzare il deficit oltre i limiti UE." if cost_mld >= 5.0 else "dimensione gestibile dentro la cornice di bilancio annuale se accompagnata da coperture asseverate MEF.")
        if cost_mld > 0.05
        else "Impatto diretto nullo o marginale sui saldi di finanza pubblica (invarianza ex Art. 81 Cost.)."
    )

    topic_map = {
        "Fisco": (
            "Modifica il carico fiscale su contribuenti o specifiche categorie, incidendo direttamente sul reddito disponibile netto.",
            "Influenza incentivi agli investimenti, semplificazione tributaria e compliance fiscale delle imprese.",
            "Incide sulla progressività del sistema tributario (art. 53 Cost.) e sulla sostenibilità delle entrate per il welfare."
        ),
        "Lavoro": (
            "Interviene su retribuzioni, tutele contrattuali o condizioni occupazionali dei lavoratori coinvolti.",
            "Modifica il costo del lavoro e la flessibilità organizzativa per PMI e imprese nazionali.",
            "Contribuisce a contrastare precarietà e divari occupazionali territoriali e di genere (Italia al 62,4% occupazione vs 70,5% UE)."
        ),
        "Sanità": (
            "Mira a migliorare accesso alle prestazioni, ridurre liste d'attesa e alleggerire la spesa sanitaria privata delle famiglie.",
            "Sostiene gli investimenti in tecnologie medicali, digitalizzazione e personale delle strutture pubbliche/accreditate.",
            "Rafforza la tenuta universalistica del Servizio Sanitario Nazionale (6,4% PIL) e l'equità tra Regioni."
        ),
        "Pensioni": (
            "Modifica requisiti di accesso o importi degli assegni previdenziali, impattando direttamente i redditi dei pensionati.",
            "Influisce sul ricambio generazionale in azienda e sugli oneri contributivi del sistema produttivo.",
            "Interagisce con la sostenibilità demografica di lungo periodo della spesa pensionistica (15,8% del PIL)."
        ),
        "Energia": (
            "Incide nel medio periodo sul costo delle bollette energetiche e sulla sicurezza degli approvvigionamenti familiari.",
            "Determina la competitività dei costi energetici per l'industria manifatturiera e stimola la filiera impiantistica.",
            "Influenza la traiettoria italiana di riduzione delle emissioni CO2 e gli impegni europei PNIEC/Fit-for-55."
        ),
        "Istruzione": (
            "Migliora qualità didattica, diritto allo studio e supporto alle famiglie con studenti e bambini.",
            "Riduce nel lungo periodo il mismatch di competenze tecniche e alimenta innovazione e produttività del sistema produttivo.",
            "Colma il divario di investimento in capitale umano rispetto alla media UE (3,7% vs 4,7% del PIL)."
        ),
        "Infrastrutture": (
            "Migliora mobilità quotidiana, sicurezza idrogeologica e qualità abitativa o urbana per i cittadini.",
            "Attiva cantieri e filiera costruzioni/ingegneria riducendo i costi logistici delle imprese italiane.",
            "Soggetto a tempi autorizzativi, valutazioni ambientali (VIA) e monitoraggio CIPESS/PNRR per evitare ritardi."
        ),
        "Immigrazione": (
            "Incide sulla percezione di sicurezza urbana, sulla gestione dell'accoglienza locale e sui canali d'ingresso lavorativo.",
            "Influisce sulla disponibilità di forza lavoro regolare nei settori a maggiore carenza (agricoltura, edilizia, assistenza).",
            "Vincolato al Patto Europeo su Migrazione e Asilo, al diritto internazionale e agli accordi bilaterali con i Paesi terzi."
        ),
        "Politica Estera": (
            "Impatto indiretto sui cittadini attraverso sicurezza strategica, prezzi energetici e stabilità geopolitica.",
            "Condiziona accordi commerciali, esportazioni, filiera della difesa e accesso ai mercati internazionali.",
            "Determina il posizionamento diplomatico dell'Italia in seno a Unione Europea, NATO, G7 e Mediterraneo."
        ),
        "Istituzioni": (
            "Modifica le regole di rappresentanza democratica, governance territoriale o efficienza della Pubblica Amministrazione.",
            "Una PA e una giustizia più rapide riducono i costi burocratici e aumentano l'attrattività per gli investimenti.",
            "Richiede pieno rispetto degli equilibri costituzionali e del coordinamento Stato-Regioni."
        ),
        "Diritti Civili": (
            "Interviene direttamente sulla sfera delle libertà individuali, inclusione sociale e tutela giuridica dei cittadini.",
            "Impatto macroeconomico diretto contenuto; effetti indiretti positivi su inclusione lavorativa e coesione sociale.",
            "Si colloca nell'alveo dei principi costituzionali (artt. 2-3 Cost.) e della giurisprudenza della Corte Costituzionale/CEDU."
        ),
    }
    fam, imp, soc = topic_map.get(topic, topic_map["Istituzioni"])
    return {
        "conti_pubblici_mercati": debt_note,
        "famiglie_lavoro": fam,
        "imprese_economia": imp,
        "servizi_societa_mondo": soc,
    }


def _verdict_from_econ_score(score: float) -> str:
    if score >= 75.0:
        return "Realisticamente Fattibile"
    if score >= 55.0:
        return "Fattibile con Condizioni"
    if score >= 30.0:
        return "Fattibilità Critica / Alto Impatto"
    return "Realisticamente Non Fattibile"


def _fondatezza_label_from_truth(score: float) -> str:
    if score >= 85.0:
        return "Solida su Evidenze Empiriche"
    if score >= 70.0:
        return "Coerente con Dati & Quadro Normativo"
    if score >= 55.0:
        return "Ipotesi Parzialmente Supportate / Dibattute"
    if score >= 35.0:
        return "Basata su Ipotesi Ottimistiche o Semplificate"
    return "Contraddetta da Evidenze Scientifiche o Giuridiche"


def run_dual_verification_deterministic(
    partito: str,
    macro_argomento: str,
    sintesi: str,
    costo_stimato: Optional[str] = None,
    coperture_dichiarate: Optional[str] = None,
    raw_text: str = "",
    tipo_azione: str = "",
    existing_status: Optional[str] = None,
    existing_truth_score: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Deterministic, zero-cost, high-precision Dual Verification Engine.
    Produces BOTH:
    1. `economic_analysis` (Coperture, Da dove arrivano i soldi, Impatto Mondo Reale, Fattibilità Realistica)
    2. `veracity_analysis` (Veridicità delle Idee, Ipotesi & Teorie Sottostanti, 4 Dimensioni Epistemiche)
    """
    # Step A: Run institutional fiscal calculation & base fact-check
    f_calc = calculate_fiscal_impact_and_coverage(
        partito=partito,
        macro_argomento=macro_argomento,
        sintesi=sintesi,
        costo_stimato=costo_stimato,
        coperture_dichiarate=coperture_dichiarate,
    )
    final_cost = f_calc["costo_stimato"]
    final_cov = f_calc["coperture_dichiarate"]
    cov_pct = calculate_financial_coverage_percentage(final_cost, final_cov, sintesi)

    feas_fc, fc_status, fc_mot, fc_src, truth_score = analyze_feasibility_and_factcheck(
        partito=partito,
        macro_argomento=macro_argomento,
        sintesi=sintesi,
        costo_stimato=final_cost,
        coperture=final_cov,
        raw_text=raw_text,
        tipo_azione=tipo_azione,
    )

    # Match deep domain profile (for rich world-impact & epistemic assumptions)
    profile = _match_verification_profile(sintesi, raw_text)
    s_low = (sintesi or "").lower()
    is_opp = (tipo_azione or "").lower() == "opposizione" or any(
        w in s_low for w in ("opposizione", "contrarietà", "abrogazione", "referendum abrogativo", "blocco definitivo")
    )

    # Parse numeric cost in billions €
    parsed_eur = parse_monetary_amount(final_cost)
    if parsed_eur is not None:
        cost_mld = round(parsed_eur / 1_000_000_000.0, 3)
    elif profile and not is_opp:
        cost_mld = float(profile.get("cost_mld_fallback", 0.0))
    else:
        cost_mld = 0.0

    # Distinguish revenue / savings from spending
    cost_low = (final_cost or "").lower()
    is_revenue_or_neutral = any(
        w in cost_low for w in ("invarianza", "saldo neutro", "risparmio", "gettito", "saldo positivo", "zero costi")
    )
    spending_mld = 0.0 if is_revenue_or_neutral else cost_mld

    impatto_pil_pct = round((spending_mld / PIL_MLD) * 100.0, 2) if spending_mld > 0 else 0.0
    impatto_manovra_pct = round((spending_mld / MANOVRA_MLD) * 100.0, 1) if spending_mld > 0 else 0.0
    unfunded_ratio = max(0.0, 1.0 - (cov_pct / 100.0))
    impatto_deficit_punti = round(impatto_pil_pct * unfunded_ratio, 2)

    funding_class, da_dove_soldi = _classify_funding_source(final_cost, final_cov, cov_pct)

    # Compute Economic Feasibility Score (0-100) — genuinely reflects macro realism!
    # Combines: coverage quality (60%) + budget scale sustainability (25%) + legal/macro feasibility (15%)
    if spending_mld <= 0.05 and "incalcolabile" not in cost_low and "non quantificabile" not in cost_low:
        scale_score = 95.0
    elif "incalcolabile" in cost_low or "non quantificabile" in cost_low:
        scale_score = 5.0
    elif spending_mld <= 2.5:
        scale_score = 90.0
    elif spending_mld <= 6.0:
        scale_score = 75.0
    elif spending_mld <= 15.0:
        scale_score = 50.0
    elif spending_mld <= 30.0:
        scale_score = 30.0
    else:
        scale_score = 10.0

    legal_econ_score = 90.0
    if fc_status == "Inattuabile" or fc_status == "Fake / Infondato":
        legal_econ_score = 15.0
    elif fc_status == "Esagerato":
        legal_econ_score = 40.0
    elif fc_status == "In attesa di copertura":
        legal_econ_score = 65.0

    econ_score = round(
        max(0.0, min(100.0, cov_pct * 0.55 + scale_score * 0.25 + legal_econ_score * 0.20)),
        1,
    )
    # Guardrail: physically/legally impossible or systemic-risk policies cannot be "Realisticamente Fattibile"
    if fc_status in ("Inattuabile", "Fake / Infondato"):
        econ_score = min(econ_score, 25.0)
    elif fc_status == "Esagerato" and spending_mld >= 8.0:
        econ_score = min(econ_score, 42.0)

    verdetto_fattibilita = _verdict_from_econ_score(econ_score)

    world_impact = (
        dict(profile["world_impact"])
        if profile and not is_opp
        else _build_generic_world_impact(macro_argomento, sintesi, spending_mld, cov_pct, is_opp)
    )

    if verdetto_fattibilita == "Realisticamente Fattibile":
        sintesi_fattibilita = (
            f"Misura realisticamente attuabile (score {econ_score:.0f}/100, copertura {cov_pct:.0f}%): "
            f"{f_calc.get('fattibilita_finanziaria') or feas_fc}"
        )
    elif verdetto_fattibilita == "Fattibile con Condizioni":
        sintesi_fattibilita = (
            f"Attuabile solo a determinate condizioni di copertura o negoziazione (score {econ_score:.0f}/100, copertura {cov_pct:.0f}%): "
            f"{f_calc.get('fattibilita_finanziaria') or feas_fc}"
        )
    elif verdetto_fattibilita == "Fattibilità Critica / Alto Impatto":
        sintesi_fattibilita = (
            f"Forte criticità realistica sui conti pubblici o sull'economia reale (score {econ_score:.0f}/100, impatto ~{impatto_manovra_pct:.0f}% di una manovra): "
            f"{f_calc.get('fattibilita_finanziaria') or feas_fc}"
        )
    else:
        sintesi_fattibilita = (
            f"Realisticamente non fattibile nel quadro finanziario, tecnico o giuridico attuale (score {econ_score:.0f}/100): "
            f"{feas_fc}"
        )

    economic_analysis = {
        "costo_stimato": final_cost,
        "costo_numerico_mld": spending_mld,
        "impatto_pil_pct": impatto_pil_pct,
        "impatto_manovra_pct": impatto_manovra_pct,
        "impatto_deficit_pil_punti": impatto_deficit_punti,
        "coperture_dichiarate": final_cov,
        "classificazione_copertura": funding_class,
        "da_dove_arrivano_i_soldi": da_dove_soldi,
        "copertura_percentuale": cov_pct,
        "fattibilita_economica_score": econ_score,
        "verdetto_fattibilita": verdetto_fattibilita,
        "impatto_mondo_reale": world_impact,
        "sintesi_fattibilita": sintesi_fattibilita,
        "fonti_economiche": list(
            dict.fromkeys(
                [
                    "MEF / Ragioneria Generale dello Stato",
                    "Ufficio Parlamentare di Bilancio (UPB)",
                    "Art. 81 Costituzione & L. 196/2009",
                ]
                + ([f_calc["fact_check_fonte"]] if f_calc.get("fact_check_fonte") else [])
            )
        ),
    }

    # Step B: Build Deep Epistemic Veracity Analysis (Verifica 2)
    if profile and not is_opp:
        dims = dict(profile["epistemic_dims"])
        assumptions = list(profile["assumptions"])
        ev_sup = list(profile["evidenze_supporto"])
        ev_crit = list(profile["evidenze_critiche"])
        ver_sources = list(dict.fromkeys(([fc_src] if fc_src else []) + list(profile.get("sources", []))))
        # Calibrate epistemic score smoothly with institutional fact-check score
        dim_avg = sum(dims.values()) / 4.0
        # Keep hard guardrails for Fake/Inattuabile/Verificato while improving granularity for programmatic items
        if fc_status in ("Fake / Infondato", "Inattuabile", "Verificato"):
            final_truth = float(truth_score)
        else:
            blended = (float(truth_score) * 0.55) + (dim_avg * 0.45)
            final_truth = float(max(0.0, min(100.0, round(blended / 5.0) * 5.0)))
    else:
        base_t = float(calculate_proposal_truthfulness_score(fc_status, truth_score))
        final_truth = base_t
        if is_opp:
            dims = {
                "evidenza_empirica": int(min(95, max(55, base_t))),
                "solidita_teoria": int(min(90, max(55, base_t))),
                "coerenza_giuridica": 90,
                "realismo_operativo": 85,
            }
            assumptions = [
                {
                    "ipotesi": f"Posizione di opposizione/contrasto politico su {macro_argomento} volta a bloccare o rivedere norme esistenti o proposte avversarie",
                    "valutazione": "Confermata",
                    "spiegazione": "Trattandosi di una posizione di indirizzo o opposizione parlamentare, è pienamente coerente con gli strumenti costituzionali (mozioni, emendamenti, referendum abrogativi ex art. 75 Cost.).",
                }
            ]
            ev_sup = [
                f"Posizione coerente con gli atti parlamentari e l'indirizzo politico dichiarato da {partito} nella XIX Legislatura.",
                "Non introduce squilibri finanziari diretti sul bilancio dello Stato.",
            ]
            ev_crit = [
                "L'opposizione a una misura non risolve automaticamente la criticità sottostante se non affiancata da una controproposta finanziata."
            ]
        else:
            dims = {
                "evidenza_empirica": int(min(95, max(10, base_t))),
                "solidita_teoria": int(min(95, max(10, base_t - (5 if cov_pct < 40 else 0)))),
                "coerenza_giuridica": int(90 if fc_status not in ("Inattuabile", "Fake / Infondato") else 20),
                "realismo_operativo": int(min(95, max(15, (base_t + econ_score) / 2.0))),
            }
            assumptions = [
                {
                    "ipotesi": f"Premessa di policy su {macro_argomento}: la misura proposta produce gli effetti attesi sui destinatari nei tempi di legislatura",
                    "valutazione": "Confermata" if base_t >= 85 else ("Parzialmente confermata" if base_t >= 65 else ("Controversa / Dibattuta" if base_t >= 40 else "Smentita / Irrealistica")),
                    "spiegazione": fc_mot or "Valutazione calibrata sui benchmark ufficiali ISTAT, MEF e sulla normativa vigente.",
                },
                {
                    "ipotesi": "Sostenibilità attuativa e amministrativa rispetto ai vincoli reali dello Stato italiano",
                    "valutazione": "Confermata" if econ_score >= 75 else ("Parzialmente confermata" if econ_score >= 55 else "Smentita / Irrealistica"),
                    "spiegazione": f"Copertura stimata al {cov_pct:.0f}% ({funding_class}); fattibilità economica valutata al {econ_score:.0f}/100.",
                },
            ]
            ev_sup = [
                fc_mot or f"Proposta formalizzata nell'ambito del programma di {partito} su {macro_argomento}."
            ]
            ev_crit = (
                [f"Criticità attuativa o di copertura: {da_dove_soldi}"]
                if econ_score < 75
                else ["L'efficacia finale resta subordinata ai decreti attuativi e alla capacità esecutiva della Pubblica Amministrazione."]
            )
        ver_sources = [fc_src] if fc_src else ["https://www.parlamento.it/leg19"]

    fondatezza_label = _fondatezza_label_from_truth(final_truth)
    veracity_analysis = {
        "status": fc_status,
        "truth_score": final_truth,
        "fondatezza_teorica_label": fondatezza_label,
        "dimensioni_epistemiche": dims,
        "ipotesi_sottostanti": assumptions,
        "evidenze_a_supporto": ev_sup,
        "evidenze_critiche": ev_crit,
        "sintesi_veridicita": fc_mot,
        "fonti_verifica": ver_sources,
    }

    return {
        "economic_analysis": economic_analysis,
        "veracity_analysis": veracity_analysis,
        "verified_by": "deterministic-v2",
    }


async def run_dual_verification(
    partito: str,
    macro_argomento: str,
    sintesi: str,
    costo_stimato: Optional[str] = None,
    coperture_dichiarate: Optional[str] = None,
    raw_text: str = "",
    tipo_azione: str = "",
    use_llm: bool = True,
) -> Dict[str, Any]:
    """
    Hybrid AI Dual Verification Engine:
    - Computes deterministic baseline with strict institutional guardrails (MEF, UPB, ISTAT, IPCC, Corte Costituzionale).
    - When an LLM provider is active and `use_llm=True`, enriches BOTH Economic Impact Analysis and Epistemic
      Assumption Veracity with contextual reasoning, while preserving hard scientific/constitutional bounds.
    """
    baseline = run_dual_verification_deterministic(
        partito=partito,
        macro_argomento=macro_argomento,
        sintesi=sintesi,
        costo_stimato=costo_stimato,
        coperture_dichiarate=coperture_dichiarate,
        raw_text=raw_text,
        tipo_azione=tipo_azione,
    )
    if not use_llm:
        return baseline

    provider_info = await llm_provider.get_active_provider_info()
    if provider_info.get("provider") == "deterministic":
        return baseline

    user_prompt = (
        f"PARTITO: {partito}\n"
        f"MACRO-ARGOMENTO: {macro_argomento}\n"
        f"TIPO AZIONE: {tipo_azione or 'Dichiarazione programmatica'}\n"
        f"PROPOSTA PROGRAMMATICA: {sintesi}\n"
        f"COSTO INIZIALE RILEVATO: {costo_stimato or baseline['economic_analysis']['costo_stimato']}\n"
        f"COPERTURE DICHIARATE: {coperture_dichiarate or baseline['economic_analysis']['coperture_dichiarate']}\n"
        f"TESTO / CONTESTO FONTE:\n{(raw_text or sintesi)[:2000]}\n\n"
        f"PARAMETRI ITALIA: PIL={PIL_MLD:.0f} Mld €, Debito={DEBITO_MLD:.0f} Mld € ({DEBITO_PIL_PCT}% PIL), "
        f"Deficit={settings.DEFICIT_PIL_PCT}% PIL, Manovra tipica={MANOVRA_MLD:.0f} Mld €, SSN={settings.SPESA_SANITARIA_SSN_MLD} Mld €.\n"
        "Esegui le due verifiche rigorose (economica + impatto mondo reale; veridicità + ipotesi/teorie reali)."
    )

    parsed, used_provider = await llm_provider.generate_structured_json(
        messages=[{"role": "user", "content": user_prompt}],
        system_prompt=DUAL_VERIFICATION_LLM_PROMPT,
        required_keys=["economic_analysis", "veracity_analysis"],
        temperature=0.1,
        max_tokens=3072,
    )
    if used_provider == "deterministic" or not isinstance(parsed, dict):
        return baseline

    # Merge LLM insights with hard institutional guardrails (never let LLM override hard Fake/Inattuabile bounds)
    hard_verdict = baseline["veracity_analysis"]["status"] in ("Fake / Infondato", "Inattuabile")

    llm_econ = parsed.get("economic_analysis")
    if isinstance(llm_econ, dict):
        ea = baseline["economic_analysis"]
        for str_k in ("costo_stimato", "coperture_dichiarate", "classificazione_copertura", "da_dove_arrivano_i_soldi", "sintesi_fattibilita"):
            if isinstance(llm_econ.get(str_k), str) and len(llm_econ[str_k].strip()) >= 10:
                ea[str_k] = llm_econ[str_k].strip()
        if isinstance(llm_econ.get("impatto_mondo_reale"), dict):
            for axis in ("conti_pubblici_mercati", "famiglie_lavoro", "imprese_economia", "servizi_societa_mondo"):
                val = llm_econ["impatto_mondo_reale"].get(axis)
                if isinstance(val, str) and len(val.strip()) >= 20:
                    ea["impatto_mondo_reale"][axis] = val.strip()
        if isinstance(llm_econ.get("fattibilita_economica_score"), (int, float)) and not hard_verdict:
            sc = max(0.0, min(100.0, float(llm_econ["fattibilita_economica_score"])))
            ea["fattibilita_economica_score"] = round(sc, 1)
            ea["verdetto_fattibilita"] = _verdict_from_econ_score(sc)
        if isinstance(llm_econ.get("copertura_percentuale"), (int, float)) and not hard_verdict:
            ea["copertura_percentuale"] = round(max(0.0, min(100.0, float(llm_econ["copertura_percentuale"]))), 1)
        if isinstance(llm_econ.get("fonti_economiche"), list) and llm_econ["fonti_economiche"]:
            ea["fonti_economiche"] = [str(x).strip() for x in llm_econ["fonti_economiche"][:6] if str(x).strip()]

    llm_ver = parsed.get("veracity_analysis")
    if isinstance(llm_ver, dict):
        va = baseline["veracity_analysis"]
        if isinstance(llm_ver.get("ipotesi_sottostanti"), list) and llm_ver["ipotesi_sottostanti"]:
            clean_assumps = []
            for item in llm_ver["ipotesi_sottostanti"][:4]:
                if isinstance(item, dict) and item.get("ipotesi") and item.get("spiegazione"):
                    clean_assumps.append({
                        "ipotesi": str(item["ipotesi"]).strip(),
                        "valutazione": str(item.get("valutazione", "Parzialmente confermata")).strip(),
                        "spiegazione": str(item["spiegazione"]).strip(),
                    })
            if clean_assumps:
                va["ipotesi_sottostanti"] = clean_assumps
        if isinstance(llm_ver.get("evidenze_a_supporto"), list) and llm_ver["evidenze_a_supporto"]:
            va["evidenze_a_supporto"] = [str(x).strip() for x in llm_ver["evidenze_a_supporto"][:4] if str(x).strip()]
        if isinstance(llm_ver.get("evidenze_critiche"), list) and llm_ver["evidenze_critiche"]:
            va["evidenze_critiche"] = [str(x).strip() for x in llm_ver["evidenze_critiche"][:4] if str(x).strip()]
        if isinstance(llm_ver.get("sintesi_veridicita"), str) and len(llm_ver["sintesi_veridicita"].strip()) >= 25:
            va["sintesi_veridicita"] = llm_ver["sintesi_veridicita"].strip()
        if not hard_verdict:
            if isinstance(llm_ver.get("dimensioni_epistemiche"), dict):
                for dk in ("evidenza_empirica", "solidita_teoria", "coerenza_giuridica", "realismo_operativo"):
                    if isinstance(llm_ver["dimensioni_epistemiche"].get(dk), (int, float)):
                        va["dimensioni_epistemiche"][dk] = int(max(0, min(100, llm_ver["dimensioni_epistemiche"][dk])))
            if isinstance(llm_ver.get("truth_score"), (int, float)):
                snapped = float(round(max(0.0, min(100.0, float(llm_ver["truth_score"]))) / 5.0) * 5.0)
                va["truth_score"] = snapped
                va["fondatezza_teorica_label"] = _fondatezza_label_from_truth(snapped)
            valid_statuses = {
                "Verificato", "Parzialmente verificato", "Posizione programmatica",
                "In attesa di copertura", "Esagerato", "Inattuabile", "Fake / Infondato",
            }
            if llm_ver.get("status") in valid_statuses:
                va["status"] = llm_ver["status"]

    baseline["verified_by"] = used_provider
    return baseline


async def analyze_custom_idea_full(
    idea_text: str,
    partito: Optional[str] = None,
    macro_argomento: Optional[str] = None,
    coperture_dichiarate: Optional[str] = None,
    costo_stimato: Optional[str] = None,
) -> Dict[str, Any]:
    """
    End-to-end live analysis of ANY arbitrary political idea, news snippet, or claim:
    1. Reformulates into a clean institutional Programmatic Declaration
    2. Executes Verification 1: Economic Coverage & Real-World Impact
    3. Executes Verification 2: Epistemic & Empirical Veracity of Underlying Assumptions
    """
    from app.ai.extractor import normalize_macro_topic, normalize_party_name
    from app.ingestion.text_extractor import detect_entities

    detected_parties, detected_topics = detect_entities(idea_text)
    resolved_party = normalize_party_name(partito) if partito else (detected_parties[0] if detected_parties else "Proposta in Analisi")
    resolved_topic = normalize_macro_topic(macro_argomento or (detected_topics[0] if detected_topics else None), idea_text)

    programmatic = await reformulate_as_programmatic_declaration(
        partito=resolved_party,
        macro_argomento=resolved_topic,
        sintesi=idea_text,
        tipo_azione="Dichiarazione programmatica",
        raw_text=idea_text,
        fonte_testata="Analisi Diretta PoliticLens AI",
        use_llm=True,
    )

    verification = await run_dual_verification(
        partito=resolved_party,
        macro_argomento=resolved_topic,
        sintesi=programmatic["titolo_programmatico"],
        costo_stimato=costo_stimato,
        coperture_dichiarate=coperture_dichiarate,
        raw_text=idea_text,
        tipo_azione="Dichiarazione programmatica",
        use_llm=True,
    )

    return {
        "partito": resolved_party,
        "macro_argomento": resolved_topic,
        "programmatic_declaration": programmatic,
        "economic_analysis": verification["economic_analysis"],
        "veracity_analysis": verification["veracity_analysis"],
        "verified_by": verification["verified_by"],
    }
