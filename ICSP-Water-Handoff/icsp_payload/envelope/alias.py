"""OPTIONAL numeric alias compression (v1..v6, o1..o6, g1..g6) for bandwidth-starved standalone links.

Not used by default: inside Sparkplug B, use Sparkplug's own metric aliases instead; over A2A,
payload size is rarely the bottleneck. Compression only renames body keys; decode restores ids.
"""
from typing import Dict, List, Tuple


def numeric_aliases(reg: dict) -> Tuple[Dict[str, str], Dict[str, str]]:
    used, prefixes, fallback = set(), {}, 0
    for net in reg["nets"]:
        nid = str(net["id"]).lower()
        cand = next((ch for ch in nid if ch.isalpha() and ch not in used), None)
        while cand is None or cand in used:
            cand, fallback = f"n{fallback}", fallback + 1
        used.add(cand)
        prefixes[net["id"]] = cand
    a2n, n2a = {}, {}
    for net in reg["nets"]:
        for i, ax in enumerate(net["axes"], 1):
            al = f"{prefixes[net['id']]}{i}"
            a2n[ax["id"]], n2a[al] = al, ax["id"]
    return a2n, n2a


def compress(msg: dict, reg: dict) -> dict:
    if msg.get("mode", "ids") != "ids":
        raise ValueError("compress() expects a payload in default 'ids' mode")
    a2n, _ = numeric_aliases(reg)
    out = dict(msg)
    out["nets"] = [{**n, "body": {a2n[k]: v for k, v in n["body"].items()}} if "body" in n else n for n in msg["nets"]]
    out["aliased"] = "numeric"
    return out


def decompress(msg: dict, reg: dict) -> dict:
    if msg.get("aliased") != "numeric":
        return msg
    _, n2a = numeric_aliases(reg)
    out = {k: v for k, v in msg.items() if k != "aliased"}
    nets: List[dict] = []
    for n in msg["nets"]:
        if "body" in n:
            bad = [k for k in n["body"] if k not in n2a]
            if bad:
                raise ValueError(f"Unknown numeric alias keys {bad}")
            n = {**n, "body": {n2a[k]: v for k, v in n["body"].items()}}
        nets.append(n)
    out["nets"] = nets
    return out
