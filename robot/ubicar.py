#!/usr/bin/env python3
"""Pone coordenadas a los lugares que no las tienen, con Nominatim (OpenStreetMap).

Uso:  python3 robot/ubicar.py [--tope 10]

Reglas de uso de Nominatim (https://operations.osmfoundation.org/policies/nominatim/): uso ocasional, 1 pedido por
segundo como mucho, identificarse y guardar los resultados. Por eso sólo se pregunta por lugares SIN coordenadas y
la respuesta queda en datos/lugares.json (`coordenadas`, `coord_fuente`, `coord_osm`: qué encontró, para revisarlo).
Un resultado fuera de Lima Metropolitana y el Callao se descarta. Para corregir uno a mano: cambiar `coordenadas` y
poner `"coord_fuente": "manual"`; nunca se vuelve a pisar.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from robot_clave import clave  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent
AGENTE = "LimaCulturalBot/0.1 (+https://dos.pe/teatro/)"
URL = "https://nominatim.openstreetmap.org/search"
# Lima Metropolitana y el Callao, con margen
SUR, NORTE, OESTE, ESTE = -12.55, -11.70, -77.25, -76.65


def preguntar(q: str, abrir=urllib.request.urlopen) -> list[dict]:
    params = urllib.parse.urlencode({"q": q, "format": "jsonv2", "limit": 3, "countrycodes": "pe",
                                     "viewbox": f"{OESTE},{NORTE},{ESTE},{SUR}", "bounded": 1})
    pedido = urllib.request.Request(f"{URL}?{params}", headers={"User-Agent": AGENTE, "Accept-Language": "es"})
    with abrir(pedido, timeout=25) as r:
        return json.loads(r.read(1_000_000))


def en_lima(lat: float, lon: float) -> bool:
    return SUR <= lat <= NORTE and OESTE <= lon <= ESTE


ABREVIATURAS = {"Jr.": "Jirón", "Av.": "Avenida", "Ca.": "Calle", "C. C.": "Centro Comercial"}


def _completa(direccion: str) -> str:
    for corta, larga in ABREVIATURAS.items():
        direccion = direccion.replace(corta, larga)
    return direccion


def _nombre(l: dict) -> str:
    return l["nombre"].split("·")[0].split("(")[0].strip()


def precision(l: dict, r: dict) -> str:
    """«lugar»: OSM nombra el lugar; «numero»: acierta el número de la calle; «calle»: sólo la calle (aproximada)."""
    hallado = clave(r.get("name") or "")
    if len(hallado) >= 5 and (hallado in clave(l["nombre"]) or clave(_nombre(l)) in hallado):
        return "lugar"
    numeros = [x for x in (l.get("direccion") or "").replace(",", " ").split() if x.isdigit()]
    partes = [p.strip() for p in (r.get("display_name") or "").split(",")]
    return "numero" if numeros and numeros[0] in partes else "calle"


def consultas(l: dict) -> list[str]:
    nombre = _nombre(l)
    dir_ = _completa(l["direccion"]) if l.get("direccion") else None
    qs = []
    if dir_:
        qs += [f"{nombre}, {dir_}, {l['distrito']}, Lima", f"{dir_}, {l['distrito']}, Lima"]
    qs.append(f"{nombre}, {l['distrito']}, Lima")
    return qs


def ubicar(lugares: dict, tope: int = 10, preguntar=preguntar, dormir=time.sleep) -> list[str]:
    hechos, pedidos = [], 0
    for lid, l in lugares.items():
        if l.get("coordenadas") or pedidos >= tope:
            continue
        mejor = None  # (rango, resultado): se queda con el más preciso; si uno nombra el lugar, no pregunta más
        for q in consultas(l):
            if pedidos >= tope:
                break
            dormir(1.1)
            pedidos += 1
            for r in preguntar(q):
                if not en_lima(float(r["lat"]), float(r["lon"])):
                    continue
                rango = ["calle", "numero", "lugar"].index(precision(l, r))
                if mejor is None or rango > mejor[0]:
                    mejor = (rango, r)
            if mejor and mejor[0] == 2:
                break
        if mejor:
            r = mejor[1]
            l["coordenadas"] = [round(float(r["lat"]), 6), round(float(r["lon"]), 6)]
            l["coord_fuente"] = "OpenStreetMap"
            l["coord_precision"] = ["calle", "numero", "lugar"][mejor[0]]
            l["coord_osm"] = r.get("display_name", "")[:200]
            hechos.append(lid)
    return hechos


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--tope", type=int, default=10, help="pedidos como mucho en esta corrida")
    a = p.parse_args(argv)
    ruta = RAIZ / "datos/lugares.json"
    lugares = json.loads(ruta.read_text(encoding="utf-8"))
    hechos = ubicar(lugares, a.tope)
    ruta.write_text(json.dumps(lugares, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    faltan = [lid for lid, l in lugares.items() if not l.get("coordenadas")]
    sys.stdout.buffer.write((f"Ubicados: {', '.join(hechos) or 'ninguno'}\nSin ubicar: {', '.join(faltan) or 'ninguno'}\n").encode())
    return 0


if __name__ == "__main__":
    sys.exit(main())
