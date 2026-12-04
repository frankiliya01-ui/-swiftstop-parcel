"""campus_map.py — a real street / satellite map of the ZUST Xiaoheshan campus (318 Liuhe Road, Hangzhou).

It shows everything the station knows, on top of real OpenStreetMap / satellite tiles:
  * the parcel station and every campus place from the delivery graph
  * each dorm's waiting parcels (colour = longest wait: green < 3 days, orange 3–4, red 5+)
  * open roads (grey), closed roads (red) and the courier trip (teal, numbered stops)
  * the courier orders at each drop point

The pins are placed approximately around the real campus. Every pin can be dragged: the popup then
shows its new latitude / longitude, so the exact spot of each building can be copied into PLACES.
The minutes on each road come from the delivery graph, not from the real street distance.
"""
from __future__ import annotations

import json

# Approximate positions on the Xiaoheshan campus. Drag a pin in the app to read a better position.
PLACES = {
    "Station":   (30.2262, 120.0262),
    "Locker":    (30.2257, 120.0270),
    "Cafeteria": (30.2276, 120.0248),
    "Library":   (30.2287, 120.0262),
    "Gym":       (30.2300, 120.0243),
    "Dorm 1":    (30.2248, 120.0243),
    "Dorm 2":    (30.2240, 120.0228),
    "Dorm 3":    (30.2257, 120.0218),
    "Dorm 4":    (30.2272, 120.0205),
    "East Gate": (30.2266, 120.0296),
}
CENTER = (30.2266, 120.0250)


def _wait_colour(days: int) -> str:
    return "#ef4444" if days >= 5 else ("#f59e0b" if days >= 3 else "#22c55e")


def map_data(state, trip: dict | None = None) -> dict:
    """Collect everything the map draws from the live station state (no phone numbers)."""
    trip = trip or {"stops": [], "path": [], "total": 0, "unreachable": []}
    dorms: dict[str, list[dict]] = {}
    for p in state.parcels.values():
        if p.status not in ("pending", "notified"):
            continue
        dorm = p.dorm.split("-")[0]
        dorms.setdefault(dorm, []).append({"name": p.name.split()[0], "room": p.dorm, "slot": p.cell,
                                           "days": state.day - p.arrived})
    orders: dict[str, list[str]] = {}
    for o in state.send_queue.to_list():
        if o.get("dest"):
            orders.setdefault(o["dest"], []).append(f"{o['id']} → {o['recipient'].split()[0]}")

    places = []
    for name, (lat, lng) in PLACES.items():
        waiting = sorted(dorms.get(name, []), key=lambda x: -x["days"])
        longest = waiting[0]["days"] if waiting else 0
        kind = "station" if name == "Station" else ("dorm" if name.startswith("Dorm") else "place")
        places.append({
            "name": name, "lat": lat, "lng": lng, "kind": kind,
            "waiting": waiting, "count": len(waiting),
            "colour": "#3b82f6" if kind == "station" else (_wait_colour(longest) if waiting else "#64748b"),
            "orders": orders.get(name, []),
            "stop": trip["stops"].index(name) + 1 if name in trip["stops"] else None,
            "cut_off": name in trip["unreachable"],
        })
    trip_line = [list(PLACES[n]) for n in trip["path"] if n in PLACES]
    return {
        "center": list(CENTER),
        "places": places,
        "open_roads": [[list(PLACES[a]), list(PLACES[b]), w, a, b]
                       for a, b, w in state.route_graph.edges() if a in PLACES and b in PLACES],
        "closed_roads": [[list(PLACES[a]), list(PLACES[b]), w, a, b]
                         for a, b, w in state.closed_roads if a in PLACES and b in PLACES],
        "trip": trip_line,
        "trip_text": " → ".join(["Station"] + trip["stops"]) + f" · {trip['total']:g} min" if trip["stops"] else "",
        "day": state.day,
    }


def map_html(data: dict, height: int = 560) -> str:
    """A self-contained Leaflet page (street map + satellite switch)."""
    return _TEMPLATE.replace("__DATA__", json.dumps(data)).replace("__H__", str(height - 10))


_TEMPLATE = r"""<!doctype html><html><head><meta charset="utf-8">
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.css">
<script src="https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.js"></script>
<style>
 html,body{margin:0;background:#0b1220;font-family:-apple-system,Segoe UI,Roboto,sans-serif}
 #map{height:__H__px;border-radius:14px}
 .pin{display:flex;align-items:center;justify-content:center;border-radius:50%;color:#fff;font-weight:700;
      font-size:12px;border:2px solid #fff;box-shadow:0 1px 6px rgba(0,0,0,.45)}
 .stop{position:absolute;top:-10px;right:-10px;background:#14b8a6;color:#04201d;border-radius:9px;
       font-size:11px;font-weight:800;padding:1px 5px;border:1.5px solid #fff}
 .lbl{background:rgba(15,23,42,.85);color:#e2e8f0;border:none;border-radius:6px;font-size:11px;padding:2px 6px;box-shadow:none}
 .lbl:before{display:none}
 .legend{background:rgba(15,23,42,.9);color:#e2e8f0;padding:8px 10px;border-radius:10px;font-size:12px;line-height:1.6}
 .legend i{display:inline-block;width:11px;height:11px;border-radius:50%;margin-right:6px;vertical-align:-1px}
 .legend b{display:inline-block;width:18px;height:3px;margin-right:6px;vertical-align:3px}
 .leaflet-popup-content{font-size:12.5px;line-height:1.45}
</style></head><body><div id="map"></div><script>
const D = __DATA__;
const map = L.map('map', {zoomControl:true}).setView(D.center, 17);
const street = L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',
  {maxZoom:19, attribution:'&copy; OpenStreetMap contributors'}).addTo(map);
const sat = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
  {maxZoom:19, attribution:'Imagery &copy; Esri'});
L.control.layers({'Street map':street, 'Satellite':sat}, {}, {position:'topright'}).addTo(map);

const esc = s => String(s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
D.open_roads.forEach(r => L.polyline([r[0], r[1]], {color:'#94a3b8', weight:3, opacity:.7, dashArray:'6 6'})
  .bindTooltip(esc(r[3]) + ' – ' + esc(r[4]) + ': ' + r[2] + ' min').addTo(map));
D.closed_roads.forEach(r => L.polyline([r[0], r[1]], {color:'#ef4444', weight:5, opacity:.95})
  .bindTooltip('CLOSED: ' + esc(r[3]) + ' – ' + esc(r[4]), {permanent:true, className:'lbl'}).addTo(map));
if (D.trip.length > 1) L.polyline(D.trip, {color:'#14b8a6', weight:7, opacity:.9}).addTo(map);

D.places.forEach(p => {
  const size = p.kind === 'station' ? 34 : (p.count ? 30 : 22);
  const label = p.kind === 'station' ? '📦' : (p.count || '');
  const ring = p.cut_off ? 'outline:3px solid #ef4444;' : '';
  const html = `<div style="position:relative"><div class="pin" style="width:${size}px;height:${size}px;background:${p.colour};${ring}">${label}</div>`
             + (p.stop ? `<span class="stop">${p.stop}</span>` : '') + '</div>';
  const icon = L.divIcon({html, className:'', iconSize:[size,size], iconAnchor:[size/2,size/2]});
  let pop = `<b>${esc(p.name)}</b>`;
  if (p.kind === 'station') pop += '<br>SwiftStop parcel station · day ' + D.day + (D.trip_text ? '<br>Courier trip: ' + esc(D.trip_text) : '');
  if (p.waiting.length) pop += '<br><u>Waiting parcels</u><br>' + p.waiting.map(w =>
      `${esc(w.name)} · ${esc(w.room)} · slot ${esc(w.slot)} · <b style="color:${w.days>=5?'#dc2626':w.days>=3?'#d97706':'#16a34a'}">${w.days}d</b>`).join('<br>');
  if (p.orders.length) pop += '<br><u>Courier drop-offs</u><br>' + p.orders.map(esc).join('<br>');
  if (p.stop) pop += `<br>Courier stop #${p.stop}`;
  if (p.cut_off) pop += '<br><b style="color:#dc2626">Cut off by a closed road</b>';
  const m = L.marker([p.lat, p.lng], {icon, draggable:true}).addTo(map).bindPopup(pop)
    .bindTooltip(esc(p.name), {permanent:true, direction:'bottom', offset:[0, size/2], className:'lbl'});
  m.on('dragend', e => { const q = e.target.getLatLng();
    m.setPopupContent(pop + `<br><code>"${esc(p.name)}": (${q.lat.toFixed(4)}, ${q.lng.toFixed(4)})</code>`).openPopup(); });
});

const lg = L.control({position:'bottomleft'});
lg.onAdd = () => { const d = L.DomUtil.create('div', 'legend'); d.innerHTML =
  '<i style="background:#3b82f6"></i>Station<br><i style="background:#22c55e"></i>Parcels waiting &lt; 3 days<br>' +
  '<i style="background:#f59e0b"></i>3–4 days<br><i style="background:#ef4444"></i>5+ days<br>' +
  '<b style="background:#14b8a6"></b>Courier trip (numbered stops)<br><b style="background:#ef4444"></b>Closed road<br>' +
  '<b style="background:#94a3b8"></b>Open road (minutes)'; return d; };
lg.addTo(map);
</script></body></html>"""
