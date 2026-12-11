"""Cross-session continuity packet creation and context assembly."""
from .core import canonical, digest, now, uid

def build_handoff(project_id: str, memories: list[dict], decisions: list[dict] | None = None) -> dict:
    ordered = sorted(memories, key=lambda x: (x.get("importance",3), x.get("updated_at","")), reverse=True)
    packet = {"id":uid(),"project_id":project_id,"created_at":now(),
              "memories":ordered[:100],"decisions":decisions or [],
              "continuity_note":"Review provenance and confidence before treating any item as established fact."}
    packet["sha256"] = digest(packet)
    return packet

def verify_handoff(packet: dict) -> bool:
    copy = dict(packet); expected = copy.pop("sha256", None)
    return bool(expected) and digest(copy) == expected

def prioritize_context(query: str, memories: list[dict], max_items: int = 20) -> list[dict]:
    from .intelligence import rank_lexical
    return rank_lexical(query, memories)[:max_items]
