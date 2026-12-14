"""Common per-attempt accounting for the ranking and matched tick comparisons."""

def valid_movement(result: dict) -> bool:
    smooth = result.get("smooth") or {}
    return (isinstance(smooth, dict) and isinstance(smooth.get("secs"), (int, float))
            and smooth["secs"] >= 60 and type(smooth.get("snaps")) is int and smooth["snaps"] >= 0)


def counts_of(r: dict, m: str):
    if m == "snaps":
        return (r["snaps"], r["secs"] / 60) if r["aim"] == "move" and r["secs"] else None
    if m == "ghost":
        return (r["ghost_pct"] * r["shots"] / 100, r["shots"]) if r["aim"] == "miss" and r["ghost_pct"] is not None and r["shots"] else None
    if m == "dmg":
        if r["aim"] not in ("body", "head") or r["unreg_pct"] is None or not r["shots"]:
            return None
        if r["aim"] == "head" and (r["head_shots"] != r["shots"] or r["head_lost_pct"] is None):
            return None
        h = r["head_shots"] if r["aim"] == "head" else 0
        lost = (r["head_lost_pct"] or 0) * h / 100 if h else 0
        # A dropped headshot loses half the intended damage, a total miss loses all.
        # Express the loss in shot equivalents so one trial contributes one observation.
        loss = r["unreg_pct"] * r["shots"] / 100 + lost
        return loss * r["shots"] / (r["shots"] + h), r["shots"]
    return None
