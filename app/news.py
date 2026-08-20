from __future__ import annotations


def gazetteer(hotspots: list[dict]) -> list[tuple[str, str]]:
    names: list[tuple[str, str]] = []
    for s in hotspots:
        names.append((s["name"], s["id"]))
        names.append((s["area"], s["id"]))
        for token in s["name"].replace("/", " ").replace("(", " ").replace(")", " ").split():
            if len(token) >= 5:
                names.append((token, s["id"]))
    # Longer names first so "King's Circle" beats "King"
    names.sort(key=lambda x: len(x[0]), reverse=True)
    return names


def match_news(articles: list[dict], hotspots: list[dict]) -> tuple[set[str], list[dict]]:
    gaz = gazetteer(hotspots)
    mentioned: set[str] = set()
    annotated = []
    for art in articles:
        text = f"{art.get('headline', '')} {art.get('outlet', '')}".lower()
        hits = []
        seen = set()
        for name, sid in gaz:
            if name.lower() in text and sid not in seen:
                seen.add(sid)
                hits.append(sid)
                mentioned.add(sid)
        annotated.append({**art, "hotspot_ids": hits})
    return mentioned, annotated
