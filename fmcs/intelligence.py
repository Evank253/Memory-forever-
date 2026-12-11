"""Deterministic local memory intelligence. No external model calls occur here."""
import re, hashlib
from collections import Counter

def classify_layer(text: str) -> str:
    s = text.lower()
    if any(x in s for x in ("todo", "next step", "currently working", "in progress", "today")): return "working"
    if any(x in s for x in ("yesterday", "last week", "on ", "happened", "conversation", "meeting")): return "episodic"
    if any(x in s for x in ("always", "prefers", "likes", "is a", "works as", "located in")): return "semantic"
    if any(x in s for x in ("how to", "steps", "procedure", "workflow", "process")): return "procedural"
    return "strategic"

def extract_candidates(text: str) -> list[dict]:
    """Conservative rule-based candidate extraction; candidates require human approval."""
    sentences = [x.strip() for x in re.split(r"(?<=[.!?])\s+", text) if x.strip()]
    out = []
    for sentence in sentences:
        if len(sentence) < 24: continue
        layer = classify_layer(sentence)
        out.append({
            "title": sentence[:90],
            "content": sentence,
            "layer": layer,
            "provenance": "AI_PROPOSED",
            "confidence": "UNCONFIRMED",
            "importance": 3,
            "approval_required": True,
            "content_fingerprint": hashlib.sha256(sentence.casefold().encode()).hexdigest()
        })
    return out

def find_duplicates(records: list[dict]) -> list[dict]:
    groups = {}
    for r in records:
        key = hashlib.sha256(" ".join((r.get("content") or "").casefold().split()).encode()).hexdigest()
        groups.setdefault(key, []).append(r.get("id"))
    return [{"fingerprint": k, "memory_ids": v} for k, v in groups.items() if len(v) > 1]

def find_contradiction_candidates(records: list[dict]) -> list[dict]:
    """Flags same-subject opposite polarity for review; does not adjudicate truth."""
    buckets = {}
    for r in records:
        text = (r.get("title", "") + " " + r.get("content", "")).casefold()
        tokens = set(re.findall(r"[a-z0-9]{4,}", text))
        polarity = -1 if re.search(r"\b(not|never|no longer|doesn't|isn't|cannot)\b", text) else 1
        key = tuple(sorted(tokens - {"never", "doesnt", "isnt", "cannot", "longer"}))
        if key: buckets.setdefault(key, []).append((r.get("id"), polarity))
    return [{"memory_ids": [x[0] for x in vals], "reason": "Possible polarity conflict; human review required"}
            for vals in buckets.values() if len(vals) > 1 and len({x[1] for x in vals}) > 1]

def rank_lexical(query: str, records: list[dict]) -> list[dict]:
    q = set(re.findall(r"[a-z0-9]{2,}", query.casefold()))
    def score(r):
        title = set(re.findall(r"[a-z0-9]{2,}", (r.get("title") or "").casefold()))
        body = set(re.findall(r"[a-z0-9]{2,}", (r.get("content") or "").casefold()))
        return 5*len(q & title) + len(q & body) + int(r.get("importance", 3))
    return sorted(records, key=score, reverse=True)
