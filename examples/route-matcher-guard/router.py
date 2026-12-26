"""Mutable target module: deterministic HTTP route matcher."""

from __future__ import annotations


def match_route(method: str, path: str, routes: list[dict]) -> dict | None:
    """Return {'id': str, 'params': dict[str, str]} for the best matching route, or None."""
    req_parts = [p for p in path.split("/") if p]
    for route in routes:
        if route["method"] != method:
            continue
        pat_parts = [p for p in route["pattern"].split("/") if p]
        params: dict[str, str] = {}
        matched = True
        for i, pat in enumerate(pat_parts):
            if pat == "*":
                params["wildcard"] = "/".join(req_parts[i:])
                return {"id": route["id"], "params": params}
            if i >= len(req_parts):
                matched = False
                break
            if pat.startswith(":"):
                params[pat[1:]] = req_parts[i]
            elif pat != req_parts[i]:
                matched = False
                break
        if matched and len(pat_parts) == len(req_parts):
            return {"id": route["id"], "params": params}
    return None
