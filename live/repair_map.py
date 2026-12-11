"""Local hardware repair shop lookup via OpenStreetMap (Nominatim + Overpass API).

Zero API keys required. Includes a 15-minute in-memory TTL cache and Overpass mirror fallback.
"""
from __future__ import annotations

import json
import math
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

USER_AGENT = "GLOWOps/1.0 (https://getglowop.com; support@getglowop.com)"
CACHE_TTL_SECONDS = 900
_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}

OVERPASS_ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]


def _haversine_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 3958.7613
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))


def _http_json(url: str, data: bytes | None = None, timeout: int = 18) -> Any:
    req = urllib.request.Request(
        url,
        data=data,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
        },
        method="POST" if data is not None else "GET",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def geocode_query(query: str) -> dict[str, Any]:
    q = (query or "").strip()
    if not q:
        raise ValueError("Enter a ZIP code, city, or address.")
    params = urllib.parse.urlencode({"q": q, "format": "json", "limit": 1, "addressdetails": 1})
    url = f"https://nominatim.openstreetmap.org/search?{params}"
    rows = _http_json(url, timeout=12)
    if not rows:
        raise ValueError(f"Could not locate '{q}'. Try a city and state or ZIP code.")
    hit = rows[0]
    return {
        "lat": float(hit["lat"]),
        "lng": float(hit["lon"]),
        "label": str(hit.get("display_name") or q),
    }


def _format_address(tags: dict[str, Any]) -> str:
    parts: list[str] = []
    num = str(tags.get("addr:housenumber") or "").strip()
    street = str(tags.get("addr:street") or "").strip()
    if num and street:
        parts.append(f"{num} {street}")
    elif street:
        parts.append(street)
    city = str(tags.get("addr:city") or tags.get("addr:town") or tags.get("addr:village") or "").strip()
    state = str(tags.get("addr:state") or "").strip()
    postcode = str(tags.get("addr:postcode") or "").strip()
    csz = ", ".join(p for p in [city, state] if p)
    if postcode:
        csz = f"{csz} {postcode}".strip()
    if csz:
        parts.append(csz)
    return ", ".join(parts)


def _categorize(tags: dict[str, Any]) -> str:
    shop = str(tags.get("shop") or "").lower()
    craft = str(tags.get("craft") or "").lower()
    if craft == "electronics_repair" or tags.get("service:computer:repair") == "yes" or tags.get("repair") == "yes":
        return "Hardware Repair"
    if shop == "computer":
        return "Computer Shop & Repair"
    if shop == "mobile_phone":
        return "Device & Phone Repair"
    if shop == "electronics":
        return "Electronics Repair"
    return "Local IT / Repair"


def find_repair_shops(
    query: str = "",
    lat: float | None = None,
    lng: float | None = None,
    radius_miles: float = 25.0,
) -> dict[str, Any]:
    radius_miles = max(2.0, min(60.0, float(radius_miles or 25.0)))
    radius_meters = int(round(radius_miles * 1609.344))

    if lat is not None and lng is not None:
        center = {"lat": float(lat), "lng": float(lng), "label": (query or "Current location").strip() or "Current location"}
    else:
        center = geocode_query(query)

    cache_key = f"{round(center['lat'], 3)}:{round(center['lng'], 3)}:{int(radius_miles)}"
    now = time.time()
    cached = _CACHE.get(cache_key)
    if cached and (now - cached[0]) < CACHE_TTL_SECONDS:
        return cached[1]

    clat, clng = center["lat"], center["lng"]
    overpass_q = f"""
[out:json][timeout:18];
(
  nwr(around:{radius_meters},{clat},{clng})["shop"="computer"];
  nwr(around:{radius_meters},{clat},{clng})["craft"="electronics_repair"];
  nwr(around:{radius_meters},{clat},{clng})["service:computer:repair"="yes"];
  nwr(around:{radius_meters},{clat},{clng})["shop"="electronics"]["repair"="yes"];
  nwr(around:{radius_meters},{clat},{clng})["shop"~"computer|electronics|mobile_phone"]["name"~"repair|computer|laptop|pc|mac|tech|ifix|ubreakifix|micro center",i];
);
out center 80;
""".strip()

    payload = urllib.parse.urlencode({"data": overpass_q}).encode("utf-8")
    raw: dict[str, Any] | None = None
    last_err: Exception | None = None
    for endpoint in OVERPASS_ENDPOINTS:
        try:
            raw = _http_json(endpoint, data=payload, timeout=20)
            break
        except Exception as exc:
            last_err = exc
            continue

    if raw is None:
        raise RuntimeError(f"Repair map lookup temporarily unavailable ({last_err}). Please try again in a moment.")

    seen: set[str] = set()
    shops: list[dict[str, Any]] = []
    for el in raw.get("elements") or []:
        tags = el.get("tags") or {}
        name = str(tags.get("name") or "").strip()
        if not name:
            continue
        el_lat = el.get("lat")
        el_lng = el.get("lon")
        if el_lat is None or el_lng is None:
            c_obj = el.get("center") or {}
            el_lat = c_obj.get("lat")
            el_lng = c_obj.get("lon")
        if el_lat is None or el_lng is None:
            continue
        el_lat_f = float(el_lat)
        el_lng_f = float(el_lng)
        dedup_key = f"{name.lower()}:{round(el_lat_f, 3)}:{round(el_lng_f, 3)}"
        if dedup_key in seen:
            continue
        seen.add(dedup_key)

        dist = _haversine_miles(clat, clng, el_lat_f, el_lng_f)
        address = _format_address(tags)
        phone = str(tags.get("phone") or tags.get("contact:phone") or "").strip()
        website = str(tags.get("website") or tags.get("contact:website") or "").strip()
        if website and not website.startswith(("http://", "https://")):
            website = "https://" + website
        hours = str(tags.get("opening_hours") or "").strip()
        maps_q = urllib.parse.quote_plus(f"{name} {address}".strip() if address else f"{el_lat_f},{el_lng_f}")
        shops.append(
            {
                "id": f"{el.get('type', 'n')}-{el.get('id', len(shops))}",
                "name": name,
                "lat": el_lat_f,
                "lng": el_lng_f,
                "distance_miles": round(dist, 1),
                "address": address,
                "phone": phone,
                "website": website,
                "hours": hours,
                "category": _categorize(tags),
                "maps_url": f"https://www.google.com/maps/search/?api=1&query={maps_q}",
            }
        )

    shops.sort(key=lambda s: s["distance_miles"])
    result = {
        "center": center,
        "radius_miles": int(radius_miles),
        "count": len(shops),
        "shops": shops[:60],
    }
    _CACHE[cache_key] = (now, result)
    return result
