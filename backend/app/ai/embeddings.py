"""
Hybrid Semantic Embedding & BM25+ Reciprocal Rank Fusion (RRF) Retrieval Engine.
Provides:
- Unified 384-dim feature-hashed semantic vectors (stemming + bigrams + character trigrams)
- Domain-calibrated Italian political-economic synonym expansion
- Exact-boundary BM25+ lexical scoring with real corpus IDF weighting
- Reciprocal Rank Fusion (RRF) combining BM25+ and semantic vector similarity
"""

import re
import math
import hashlib
from collections import Counter
from typing import List, Dict, Tuple, Set, Optional
import numpy as np

DIMENSION = 384

ITALIAN_STOPWORDS = {
    "il", "lo", "la", "i", "gli", "le", "un", "uno", "una", "di", "a", "da", "in",
    "con", "su", "per", "tra", "fra", "del", "dello", "della", "dei", "degli", "delle",
    "al", "allo", "alla", "ai", "agli", "alle", "dal", "dallo", "dalla", "dai", "dagli", "dalle",
    "nel", "nello", "nella", "nei", "negli", "nelle", "sul", "sullo", "sulla", "sui", "sugli", "sulle",
    "e", "ed", "o", "od", "ma", "se", "che", "chi", "cui", "non", "piu", "più", "come", "anche",
    "sono", "stato", "stata", "stati", "state", "essere", "avere", "tutti", "tutte", "tutto",
    "questo", "questa", "questi", "queste", "quello", "quella", "ogni", "suo", "sua", "loro",
    "verso", "senza", "oltre", "fino", "circa", "quale", "quali", "quanto", "quanta", "quanti",
    "dove", "quando", "perche", "perché", "cosa", "cose", "fatto", "fanno", "fare", "puo", "può",
    "della", "delle", "degli", "sulla", "sulle", "nel", "nella", "degli", "alla", "alle",
}

# Political & Economic Domain Synonym Graph (bidirectional concept bridging for high-recall Italian RAG)
POLITICAL_SYNONYM_GROUPS: List[Set[str]] = [
    {"fisco", "tasse", "imposte", "irpef", "aliquote", "tassazione", "erariale", "tributi", "pressione"},
    {"flat", "forfettario", "aliquota", "partite"},
    {"stipendi", "salari", "retribuzioni", "busta", "salario", "cuneo", "lavoro"},
    {"pensioni", "pensione", "previdenza", "inps", "fornero", "quota", "contributi", "tfr"},
    {"sanita", "sanità", "ospedali", "medici", "infermieri", "ssn", "fsn", "salute", "attesa", "cup", "ticket"},
    {"energia", "bollette", "elettricita", "elettricità", "gas", "luce", "carburanti", "accise"},
    {"nucleare", "smr", "reattori", "microreattori", "fissione"},
    {"rinnovabili", "fotovoltaico", "solare", "eolico", "green", "decarbonizzazione", "clima", "ambiente"},
    {"scuola", "istruzione", "universita", "università", "docenti", "insegnanti", "studenti", "ricerca", "nidi"},
    {"immigrazione", "migranti", "sbarchi", "frontiere", "rimpatri", "cpr", "albania", "asilo", "flussi"},
    {"giustizia", "magistrati", "csm", "carriere", "carceri", "processo", "garantismo"},
    {"autonomia", "regionalismo", "calderoli", "lep", "regioni"},
    {"premierato", "elezione", "costituzione", "riforma", "sindaco"},
    {"difesa", "nato", "armi", "militari", "ucraina", "esercito", "esteri", "guerra", "pace"},
    {"infrastrutture", "ponte", "stretto", "ferrovie", "treni", "trasporti", "tav", "opere", "idrica"},
    {"casa", "alloggi", "affitti", "cedolare", "mutui", "edilizia", "superbonus"},
    {"cittadinanza", "ius", "scholae", "soli", "diritti", "cannabis", "eutanasia", "vita"},
    {"debito", "deficit", "bilancio", "coperture", "mef", "upb", "spread", "manovra", "pil", "patto"},
    {"patrimoniale", "patrimoni", "ricchezze", "extraprofitti", "banche", "evasione"},
]

_TERM_TO_SYNONYMS: Dict[str, Set[str]] = {}
for _grp in POLITICAL_SYNONYM_GROUPS:
    for _t in _grp:
        _TERM_TO_SYNONYMS.setdefault(_t, set()).update(_grp - {_t})


def _strip_accents(s: str) -> str:
    return (
        s.replace("à", "a")
        .replace("è", "e")
        .replace("é", "e")
        .replace("ì", "i")
        .replace("ò", "o")
        .replace("ù", "u")
    )


def italian_light_stem(word: str) -> str:
    """Lightweight, deterministic Italian morphological stemmer for high-precision lexical matching."""
    w = _strip_accents(word.lower())
    if len(w) <= 4:
        return w
    for suffix in (
        "azioni", "azione", "imenti", "imento", "amenti", "amento",
        "bilita", "tivita", "mente", "zioni", "zione", "ismo", "ista", "isti", "iste",
        "atore", "atori", "atrice", "atrici", "aggio", "enze", "enza", "anze", "anza",
        "abili", "abile", "ibili", "ibile", "ario", "aria", "ari", "arie",
        "tivo", "tiva", "tivi", "tive", "ico", "ica", "ici", "iche",
        "are", "ere", "ire", "ato", "ata", "ati", "ate", "ito", "ita", "iti", "ite",
    ):
        if w.endswith(suffix) and len(w) - len(suffix) >= 4:
            return w[: -len(suffix)]
    if w[-1] in ("a", "e", "i", "o") and len(w) >= 5:
        return w[:-1]
    return w


def tokenize_italian(text: str, stem: bool = True) -> List[str]:
    """Tokenizes Italian text cleanly with stopword removal and optional light stemming."""
    raw_words = re.findall(r"[a-zA-ZÀ-ÿ0-9]+", (text or "").lower())
    tokens: List[str] = []
    for w in raw_words:
        if w in ITALIAN_STOPWORDS:
            continue
        if len(w) <= 1 and not w.isdigit():
            continue
        tokens.append(italian_light_stem(w) if stem else _strip_accents(w))
    return tokens


def expand_query_terms(query: str) -> Tuple[List[str], List[str]]:
    """
    Returns (primary_stemmed_tokens, expanded_synonym_stemmed_tokens)
    for high-precision query understanding without diluting primary terms.
    """
    raw_words = re.findall(r"[a-zA-ZÀ-ÿ0-9]+", (query or "").lower())
    primary: List[str] = []
    expanded: Set[str] = set()
    for w in raw_words:
        if w in ITALIAN_STOPWORDS or (len(w) <= 1 and not w.isdigit()):
            continue
        w_norm = _strip_accents(w)
        stem = italian_light_stem(w)
        primary.append(stem)
        for cand in (w, w_norm):
            if cand in _TERM_TO_SYNONYMS:
                for syn in _TERM_TO_SYNONYMS[cand]:
                    expanded.add(italian_light_stem(syn))
    expanded -= set(primary)
    return primary, list(expanded)


def _stable_hash(s: str) -> int:
    """Computes stable 32-bit integer hash independent of Python process hash randomization."""
    return int(hashlib.md5(s.encode("utf-8")).hexdigest()[:8], 16)


def _normalize_vector(vec: np.ndarray) -> np.ndarray:
    norm = np.linalg.norm(vec)
    if norm > 0:
        return vec / norm
    return vec


def _standardize_dimension(v: List[float], target_dim: int = DIMENSION) -> np.ndarray:
    """Standardizes any vector to target_dim (default 384) and applies L2 normalization."""
    if not v:
        return np.zeros(target_dim, dtype=np.float32)
    arr = np.array(v, dtype=np.float32)
    current_dim = len(arr)
    if current_dim == target_dim:
        return _normalize_vector(arr)

    x_old = np.linspace(0.0, 1.0, current_dim)
    x_new = np.linspace(0.0, 1.0, target_dim)
    resampled = np.interp(x_new, x_old, arr)
    return _normalize_vector(resampled)


def _local_deterministic_embedding(text: str, dim: int = DIMENSION) -> List[float]:
    """
    High-fidelity deterministic local text embedding generator (consistent 384-dim space).
    Uses stopword-filtered content words, Italian stems, word bigrams (e.g. 'salario_minimo',
    'quota_41', 'cuneo_fiscale'), signed random projection (Feature Hashing), and character trigrams.
    """
    raw_words = re.findall(r"[a-zA-ZÀ-ÿ0-9]+", (text or "").lower())
    content_words = [w for w in raw_words if (len(w) > 2 or w.isdigit()) and w not in ITALIAN_STOPWORDS]
    if not content_words:
        content_words = raw_words

    vec = np.zeros(dim, dtype=np.float32)
    if not content_words:
        return vec.tolist()

    def _add_feature(feat: str, weight: float):
        h = _stable_hash(feat)
        idx = h % dim
        sign = 1.0 if ((h >> 16) & 1) == 0 else -1.0
        vec[idx] += sign * weight

    for i, word in enumerate(content_words):
        _add_feature(f"w:{word}", 1.2)
        stem = italian_light_stem(word)
        if stem != word:
            _add_feature(f"st:{stem}", 0.85)
        if len(word) >= 6:
            _add_feature(f"s:{word[:5]}", 0.5)

        if i < len(content_words) - 1:
            _add_feature(f"bg:{word}_{content_words[i + 1]}", 1.5)

        if len(word) >= 4:
            for j in range(len(word) - 2):
                _add_feature(f"c3:{word[j:j + 3]}", 0.22)

    vec = _normalize_vector(vec)
    return vec.tolist()


async def get_text_embedding(text: str) -> List[float]:
    """Returns consistent 384-dim text embedding aligned with the indexed database vector space."""
    return _local_deterministic_embedding(text, DIMENSION)


def cosine_similarity(v1: List[float], v2: List[float]) -> float:
    """Computes cosine similarity between two vector lists."""
    if not v1 or not v2:
        return 0.0
    if len(v1) == DIMENSION and len(v2) == DIMENSION:
        a = np.array(v1, dtype=np.float32)
        b = np.array(v2, dtype=np.float32)
    else:
        a = _standardize_dimension(v1, DIMENSION)
        b = _standardize_dimension(v2, DIMENSION)
    norm_a = np.linalg.norm(a)
    norm_b = np.linalg.norm(b)
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return float(np.dot(a, b) / (norm_a * norm_b))


class BM25Index:
    """
    Lightweight, zero-dependency BM25+ inverted index for Italian policy documents.
    Automatically computes exact corpus IDF and length normalization.
    """

    def __init__(self, k1: float = 1.5, b: float = 0.75, delta: float = 0.5):
        self.k1 = k1
        self.b = b
        self.delta = delta
        self.doc_ids: List[int] = []
        self.doc_tfs: List[Counter] = []
        self.doc_lens: List[int] = []
        self.avg_dl: float = 1.0
        self.idf: Dict[str, float] = {}
        self.signature: Tuple[int, int] = (0, 0)

    def build(self, docs: List[Tuple[int, str]]):
        """Builds BM25+ index over [(doc_id, text), ...]."""
        sig = (len(docs), sum(d[0] for d in docs) if docs else 0)
        if sig == self.signature and self.doc_ids:
            return
        self.signature = sig
        self.doc_ids = []
        self.doc_tfs = []
        self.doc_lens = []
        df: Counter = Counter()

        for doc_id, text in docs:
            toks = tokenize_italian(text, stem=True)
            tf = Counter(toks)
            self.doc_ids.append(doc_id)
            self.doc_tfs.append(tf)
            self.doc_lens.append(len(toks))
            for term in tf.keys():
                df[term] += 1

        n_docs = len(self.doc_ids)
        self.avg_dl = (sum(self.doc_lens) / n_docs) if n_docs > 0 else 1.0
        self.idf = {
            term: math.log(((n_docs - freq + 0.5) / (freq + 0.5)) + 1.0)
            for term, freq in df.items()
        }

    def score_query(self, query: str) -> Dict[int, float]:
        """Returns {doc_id: bm25_plus_score} using primary terms (weight 1.0) + synonyms (weight 0.35)."""
        primary, expanded = expand_query_terms(query)
        if not primary and not expanded:
            return {}
        scores: Dict[int, float] = {}
        weighted_terms = [(t, 1.0) for t in primary] + [(t, 0.35) for t in expanded]

        for idx, doc_id in enumerate(self.doc_ids):
            tf_map = self.doc_tfs[idx]
            dl = self.doc_lens[idx]
            norm_len = 1.0 - self.b + self.b * (dl / max(1.0, self.avg_dl))
            total = 0.0
            for term, weight in weighted_terms:
                tf = tf_map.get(term, 0)
                if tf <= 0:
                    continue
                idf = self.idf.get(term, 0.0)
                if idf <= 0:
                    continue
                denom = tf + self.k1 * norm_len
                total += weight * idf * (((tf * (self.k1 + 1.0)) / denom) + self.delta)
            if total > 0:
                scores[doc_id] = total
        return scores


def reciprocal_rank_fusion(
    ranked_lists: List[List[Tuple[int, float]]],
    weights: Optional[List[float]] = None,
    k: int = 60,
) -> Dict[int, float]:
    """
    Combines multiple ranked retrieval lists via weighted Reciprocal Rank Fusion (RRF).
    Scale-invariant and robust against score distribution mismatch between BM25 and cosine similarity.
    """
    if weights is None:
        weights = [1.0] * len(ranked_lists)
    fused: Dict[int, float] = {}
    for rlist, w in zip(ranked_lists, weights):
        sorted_items = sorted(rlist, key=lambda x: x[1], reverse=True)
        for rank, (doc_id, score) in enumerate(sorted_items, start=1):
            if score <= 0:
                continue
            fused[doc_id] = fused.get(doc_id, 0.0) + (w / (k + rank))
    return fused


_global_bm25_index = BM25Index()


def get_bm25_index() -> BM25Index:
    return _global_bm25_index
