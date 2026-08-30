"""
SansTrace – Strengthened constrained rewrite engine + validation.
Targets statistical watermarks (SynthID-Text / Claude family) while
preserving meaning, facts, and readability.
"""

from __future__ import annotations

import os
import re
import asyncio
from typing import Optional, Dict, Any, List, Tuple
from dataclasses import dataclass, field

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

# ---------------------------------------------------------------------------
# Lazy embedding model
# ---------------------------------------------------------------------------

_sentence_model = None


def _get_sentence_model():
    global _sentence_model
    if _sentence_model is None:
        try:
            from sentence_transformers import SentenceTransformer
            _sentence_model = SentenceTransformer("all-MiniLM-L6-v2")
        except Exception:
            _sentence_model = False
    return _sentence_model


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass
class RewriteResult:
    original: str
    rewritten: str
    similarity: float
    token_change_ratio: float
    validation_passed: bool
    warnings: List[str] = field(default_factory=list)
    diff_html: Optional[str] = None
    report: Dict[str, Any] = field(default_factory=dict)
    passes_used: int = 1


# ---------------------------------------------------------------------------
# Prompts – tuned for watermark dispersion with high fidelity
# ---------------------------------------------------------------------------

SYSTEM_PROMPT_BALANCED = """You are an expert editor. Rewrite the text so that vocabulary, sentence rhythm, and structure vary naturally while every fact, number, named entity, date, quotation, and logical claim remains exactly the same.

Strict rules:
1. Never invent, omit, exaggerate, or alter any factual content.
2. Keep all numbers, proper names, technical terms, and direct quotations unchanged unless a true synonym exists that does not shift meaning.
3. Prefer natural human variation over mechanical synonym lists.
4. Change sentence openings and lengths where it improves flow.
5. Maintain the original language and stay within ±15 % of the original length.
6. Output ONLY the rewritten text. No commentary, no markdown, no labels.
"""

SYSTEM_PROMPT_AGGRESSIVE = """You are an expert editor performing a thorough stylistic rewrite. Your goal is to produce a version that is semantically identical but uses substantially different wording and sentence construction.

Strict rules:
1. Preserve every fact, number, named entity, date, quotation, and claim exactly.
2. Actively vary vocabulary and sentence structure — aim for noticeable lexical diversity.
3. Do not add opinions, examples, or new information.
4. Keep the original language and approximate length (±20 %).
5. Output ONLY the rewritten text. No preamble or explanation.
"""

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _word_tokens(text: str) -> List[str]:
    return re.findall(r"\b\w+\b", text.lower())


def _token_change_ratio(original: str, rewritten: str) -> float:
    from collections import Counter
    o = Counter(_word_tokens(original))
    r = Counter(_word_tokens(rewritten))
    if not o:
        return 0.0
    common = sum((o & r).values())
    return 1.0 - (common / sum(o.values()))


def compute_similarity(a: str, b: str) -> float:
    model = _get_sentence_model()
    if not model:
        sa, sb = set(_word_tokens(a)), set(_word_tokens(b))
        if not sa or not sb:
            return 0.0
        return len(sa & sb) / len(sa | sb)
    emb = model.encode([a, b], normalize_embeddings=True)
    return float(emb[0] @ emb[1])


def generate_diff_html(original: str, rewritten: str) -> str:
    try:
        import diff_match_patch as dmp_module
        dmp = dmp_module.diff_match_patch()
        diffs = dmp.diff_main(original, rewritten)
        dmp.diff_cleanupSemantic(diffs)
        return dmp.diff_prettyHtml(diffs)
    except Exception:
        return "<p>Diff unavailable</p>"


def _split_into_chunks(text: str, max_chars: int = 2800) -> List[str]:
    """Semantic-ish chunking on paragraph boundaries."""
    if len(text) <= max_chars:
        return [text]

    paragraphs = re.split(r"(\n\s*\n)", text)
    chunks: List[str] = []
    current = ""

    for part in paragraphs:
        if len(current) + len(part) <= max_chars:
            current += part
        else:
            if current.strip():
                chunks.append(current.strip())
            # if a single paragraph is huge, hard-split
            if len(part) > max_chars:
                for i in range(0, len(part), max_chars):
                    chunks.append(part[i : i + max_chars].strip())
                current = ""
            else:
                current = part
    if current.strip():
        chunks.append(current.strip())
    return chunks


# ---------------------------------------------------------------------------
# LLM call
# ---------------------------------------------------------------------------

@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
async def call_llm(
    text: str,
    *,
    system_prompt: str,
    model: str = "llama-3.1-8b-instant",
    temperature: float = 0.30,
    frequency_penalty: float = 0.75,
    presence_penalty: float = 0.40,
    max_tokens: int = 4096,
) -> str:
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        return _local_fallback(text)

    url = "https://api.groq.com/openai/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": text},
        ],
        "temperature": temperature,
        "frequency_penalty": frequency_penalty,
        "presence_penalty": presence_penalty,
        "max_tokens": max_tokens,
    }

    async with httpx.AsyncClient(timeout=90.0) as client:
        resp = await client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()
        content = data["choices"][0]["message"]["content"].strip()
        # strip accidental markdown fences
        content = re.sub(r"^```[a-zA-Z]*\n?", "", content)
        content = re.sub(r"\n?```$", "", content)
        return content.strip()


def _local_fallback(text: str) -> str:
    return (
        text
        + "\n\n[SansTrace local fallback – set GROQ_API_KEY for real constrained rewriting]"
    )


# ---------------------------------------------------------------------------
# Main pipeline
# ---------------------------------------------------------------------------

async def rewrite_text(
    text: str,
    *,
    aggressive: bool = False,
    multipass: bool = False,
    min_similarity: float = 0.88,
    min_token_change: float = 0.28,
    model: str = "llama-3.1-8b-instant",
) -> RewriteResult:
    """
    Full strengthened pipeline:
    1. Chunk long text
    2. Constrained rewrite (1 or 2 passes)
    3. Validation + warnings
    4. Diff generation
    """
    warnings: List[str] = []
    system_prompt = SYSTEM_PROMPT_AGGRESSIVE if aggressive else SYSTEM_PROMPT_BALANCED

    temperature = 0.42 if aggressive else 0.28
    freq_penalty = 0.95 if aggressive else 0.75
    pres_penalty = 0.55 if aggressive else 0.40
    target_change = 0.38 if aggressive else min_token_change

    chunks = _split_into_chunks(text)
    rewritten_chunks: List[str] = []

    for chunk in chunks:
        rewritten = await call_llm(
            chunk,
            system_prompt=system_prompt,
            model=model,
            temperature=temperature,
            frequency_penalty=freq_penalty,
            presence_penalty=pres_penalty,
        )
        rewritten_chunks.append(rewritten)

    result_text = "\n\n".join(rewritten_chunks)
    passes_used = 1

    # Optional second pass for higher dispersion
    if multipass or (aggressive and _token_change_ratio(text, result_text) < target_change):
        second_chunks = _split_into_chunks(result_text)
        second_out: List[str] = []
        for chunk in second_chunks:
            rewritten = await call_llm(
                chunk,
                system_prompt=SYSTEM_PROMPT_AGGRESSIVE,
                model=model,
                temperature=0.45,
                frequency_penalty=1.0,
                presence_penalty=0.6,
            )
            second_out.append(rewritten)
        result_text = "\n\n".join(second_out)
        passes_used = 2

    similarity = compute_similarity(text, result_text)
    change_ratio = _token_change_ratio(text, result_text)

    validation_passed = True
    if similarity < min_similarity:
        validation_passed = False
        warnings.append(
            f"Semantic similarity {similarity:.3f} is below the safety threshold "
            f"({min_similarity}). Meaning drift risk is elevated."
        )
    if change_ratio < target_change:
        warnings.append(
            f"Token change ratio {change_ratio:.3f} is modest. "
            "Statistical pattern reduction may be limited on this text."
        )
    if len(result_text) < 0.6 * len(text) or len(result_text) > 1.6 * len(text):
        warnings.append("Length changed more than expected – review carefully.")

    diff_html = generate_diff_html(text, result_text)

    report = {
        "similarity": round(similarity, 4),
        "token_change_ratio": round(change_ratio, 4),
        "original_tokens": len(_word_tokens(text)),
        "rewritten_tokens": len(_word_tokens(result_text)),
        "validation_passed": validation_passed,
        "mode": "aggressive" if aggressive else "balanced",
        "multipass": passes_used > 1,
        "passes_used": passes_used,
        "chunks": len(chunks),
    }

    return RewriteResult(
        original=text,
        rewritten=result_text,
        similarity=similarity,
        token_change_ratio=change_ratio,
        validation_passed=validation_passed,
        warnings=warnings,
        diff_html=diff_html,
        report=report,
        passes_used=passes_used,
    )
