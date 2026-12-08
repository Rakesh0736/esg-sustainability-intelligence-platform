import re
from typing import Any, Dict, List, Optional
import numpy as np
from rank_bm25 import BM25Okapi
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


def _tokenize(text: str) -> List[str]:
    return re.findall(r"[a-z0-9]+", (text or "").lower())


def _jaccard(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


class HybridRAGEngine:
    """
    Hybrid Retrieval Engine combining:
    - BM25 lexical/keyword scoring
    - TF-IDF (word + char_wb n-gram) semantic cosine similarity
    - Metadata filtering (period, company, facility, source_tier)
    - Primary vs Secondary source separation
    - Duplicate evidence detection (content hash + >=0.85 Jaccard similarity)
    """

    def deduplicate_chunks(self, chunks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        seen_hashes: Dict[str, str] = {}
        seen_tokens: List[tuple] = []
        processed: List[Dict[str, Any]] = []

        for idx, ch in enumerate(chunks):
            cid = ch.get("id") or f"chunk_{idx}"
            c_hash = ch.get("content_hash") or ""
            toks = set(_tokenize(ch.get("text", "")))
            is_dup = False
            dup_of = None

            if c_hash and c_hash in seen_hashes:
                is_dup = True
                dup_of = seen_hashes[c_hash]
            else:
                for prev_id, prev_toks in seen_tokens:
                    if len(toks) > 8 and _jaccard(toks, prev_toks) >= 0.85:
                        is_dup = True
                        dup_of = prev_id
                        break

            if not is_dup:
                if c_hash:
                    seen_hashes[c_hash] = cid
                seen_tokens.append((cid, toks))

            item = dict(ch)
            item["is_duplicate"] = is_dup
            item["duplicate_of_id"] = dup_of
            processed.append(item)
        return processed

    def search(
        self,
        query: str,
        chunks: List[Dict[str, Any]],
        period: Optional[str] = None,
        company: Optional[str] = None,
        facility: Optional[str] = None,
        top_k: int = 6,
        include_duplicates: bool = False,
    ) -> Dict[str, Any]:
        filtered: List[Dict[str, Any]] = []
        duplicates_suppressed = 0

        for ch in chunks:
            if not include_duplicates and ch.get("is_duplicate"):
                duplicates_suppressed += 1
                continue
            if period and ch.get("period") and str(ch["period"]) != str(period):
                continue
            if company and ch.get("company") and company.lower() not in ch["company"].lower():
                continue
            if facility and ch.get("facility") and facility.lower() not in ch["facility"].lower():
                continue
            filtered.append(ch)

        if not filtered:
            return {
                "query": query,
                "primary_results": [],
                "secondary_results": [],
                "duplicates_suppressed": duplicates_suppressed,
            }

        corpus_texts = [c.get("text", "") for c in filtered]
        tokenized_corpus = [_tokenize(t) for t in corpus_texts]
        bm25 = BM25Okapi(tokenized_corpus)
        q_tokens = _tokenize(query)
        bm25_scores = np.array(bm25.get_scores(q_tokens), dtype=float)
        if bm25_scores.max() > 0:
            bm25_scores = bm25_scores / bm25_scores.max()

        vec = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)
        try:
            mat = vec.fit_transform(corpus_texts + [query])
            sem_scores = cosine_similarity(mat[-1], mat[:-1]).flatten()
        except ValueError:
            sem_scores = np.zeros(len(filtered), dtype=float)

        combined = 0.45 * bm25_scores + 0.55 * sem_scores
        ranked_indices = np.argsort(-combined)

        primary_results: List[Dict[str, Any]] = []
        secondary_results: List[Dict[str, Any]] = []

        for idx in ranked_indices:
            score = float(combined[idx])
            if score <= 0.01 and len(primary_results) + len(secondary_results) >= 2:
                continue
            ch = dict(filtered[int(idx)])
            ch["hybrid_score"] = round(score, 4)
            ch["bm25_score"] = round(float(bm25_scores[int(idx)]), 4)
            ch["semantic_score"] = round(float(sem_scores[int(idx)]), 4)

            if ch.get("source_tier", "primary") == "primary":
                if len(primary_results) < top_k:
                    primary_results.append(ch)
            else:
                if len(secondary_results) < top_k:
                    secondary_results.append(ch)

            if len(primary_results) >= top_k and len(secondary_results) >= top_k:
                break

        return {
            "query": query,
            "primary_results": primary_results,
            "secondary_results": secondary_results,
            "duplicates_suppressed": duplicates_suppressed,
        }
