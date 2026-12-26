#!/usr/bin/env python3
"""El robot de la agenda: lee las fuentes, propone los eventos nuevos y escribe un resumen para el Pull Request.

Uso:  python3 robot/robot.py [--resumen resumen.md] [--tope 30]

- Sólo abre las páginas que no vio nunca (robot/visto.json guarda cada url y qué se decidió).
- Un evento nuevo se escribe en datos/eventos/; un lugar nuevo, en datos/lugares.json. Se revisa en el PR:
  aceptar el PR = publicar; borrar un archivo en el PR = descartarlo (su url ya queda en visto.json y no vuelve).
- Si ya teníamos el evento (mismo título y lugar), sólo se le suma la fuente.
- Nunca inventa: lo que la página no dice queda fuera; el resto lo completa quien revisa.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "robot"))
import armar  # noqa: E402
import enlima  # noqa: E402
from red import Cliente, Prohibido  # noqa: E402

VISTO = RAIZ / "robot/visto.json"


def hoy_lima() -> str:
    return (datetime.now(timezone.utc) - timedelta(hours=5)).date().isoformat()


def clave(texto: str) -> str:
    t = unicodedata.normalize("NFD", texto or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")


def _leer_json(ruta: Path, defecto):
    return json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else defecto


def _escribir_json(ruta: Path, datos):
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def mismo_titulo(a: str, b: str) -> bool:
    """«Herencias invertidas» y «Herencias Invertidas: exposición colectiva» son el mismo."""
    a, b = clave(a), clave(b)
    corto, largo = sorted((a, b), key=len)
    return a == b or (len(corto) >= 8 and largo.startswith(corto))


def se_cruzan(viejo: dict, nuevo: dict) -> bool:
    if viejo.get("permanente") or not viejo.get("desde"):
        return True
    return viejo["desde"] <= (nuevo.get("hasta") or nuevo["desde"]) and nuevo["desde"] <= (viejo.get("hasta") or viejo["desde"])


def buscar_lugar(raw: dict, lugares: dict) -> str | None:
    nombre = clave(raw["lugar"])
    if not nombre:
        return None
    for lid, l in lugares.items():
        partes = [clave(p) for p in re.split(r"[·(]", l["nombre"])]
        if nombre == lid or nombre in partes or nombre == clave(l["nombre"]):
            return lid
        if raw["direccion"] and l.get("direccion") and clave(raw["direccion"]) == clave(l["direccion"]) \
                and clave(raw["distrito"]) == clave(l["distrito"]):
            return lid
    return None


class Robot:
    def __init__(self, cliente: Cliente, raiz: Path = RAIZ, hoy: str | None = None, tope: int = 30):
        self.cliente, self.raiz, self.tope = cliente, raiz, tope
        self.hoy = hoy or hoy_lima()
        self.lugares, self.eventos = armar.cargar(raiz)
        self.visto = _leer_json(raiz / "robot/visto.json", {})
        self.nuevos, self.lugares_nuevos, self.fuentes_sumadas, self.errores = [], [], [], []
        self.fuera = 0

    def conocidas(self) -> set[str]:
        return set(self.visto) | {f["url"] for e in self.eventos for f in e["fuentes"]}

    def correr(self):
        candidatas = []
        for listado in enlima.LISTADOS:
            try:
                candidatas += enlima.enlaces(self.cliente.leer(listado))
            except Exception as err:  # una sección caída no para a las demás
                self.errores.append(f"{listado}: {err}")
        conocidas = self.conocidas()
        pendientes = [u for u in dict.fromkeys(candidatas) if u not in conocidas]
        for url in pendientes[: self.tope]:
            try:
                self.visto[url] = {"fecha": self.hoy, "resultado": self.procesar(url)}
            except Prohibido as err:
                self.errores.append(str(err))
            except Exception as err:
                self.errores.append(f"{url}: {type(err).__name__}: {err}")
        if len(pendientes) > self.tope:
            self.errores.append(f"quedaron {len(pendientes) - self.tope} páginas para la próxima corrida (tope {self.tope})")
        self.guardar()

    def procesar(self, url: str) -> str:
        raw = enlima.leer(self.cliente.leer(url))
        e = enlima.a_evento(raw, url)
        if not e:
            self.fuera += 1
            return "fuera"
        if (e.get("hasta") or e["desde"]) < self.hoy:
            self.fuera += 1
            return "pasado"
        lid = buscar_lugar(raw, self.lugares)
        if lid is None:
            lid = clave(raw["lugar"])[:50] or "lugar-sin-nombre"
            self.lugares[lid] = {"nombre": raw["lugar"] or "Lugar por confirmar", "direccion": raw["direccion"] or None,
                                 "distrito": raw["distrito"] or "Lima", "tipo": "por confirmar", "web": None}
            self.lugares_nuevos.append(lid)
        e["lugar"] = lid
        # ¿ya lo teníamos? mismo título y mismo lugar → sólo se suma la fuente
        for viejo in self.eventos:
            if viejo["lugar"] == lid and mismo_titulo(viejo["titulo"], e["titulo"]) and se_cruzan(viejo, e):
                viejo["fuentes"].append({**e["fuentes"][0], "visto": self.hoy})
                self.fuentes_sumadas.append(viejo)
                return f"repetido:{viejo['id']}"
        base = f"{clave(e['titulo'])[:60].strip('-')}-{e['desde'][:4]}"
        eid, n = base, 2
        ids = {x["id"] for x in self.eventos}
        while eid in ids:
            eid, n = f"{base}-{n}", n + 1
        e = {"id": eid, **e, "descubierto": self.hoy, "verificado": self.hoy}
        e["fuentes"][0]["visto"] = self.hoy
        armar.validar(e, eid, self.lugares)
        self.eventos.append(e)
        self.nuevos.append(e)
        return eid

    def guardar(self):
        d = self.raiz / "datos"
        for e in self.nuevos + self.fuentes_sumadas:
            _escribir_json(d / f"eventos/{e['id']}.json", e)
        if self.lugares_nuevos:
            _escribir_json(d / "lugares.json", self.lugares)
        _escribir_json(self.raiz / "robot/visto.json", dict(sorted(self.visto.items())))

    def resumen(self) -> str:
        sitio = "https://dos.pe/teatro/evento"
        r = [f"Corrida del robot del {self.hoy} ({self.cliente.pedidos} pedidos).", ""]
        if self.nuevos:
            r += ["### Eventos nuevos", "", "Revisa cada uno contra su fuente. Para descartar uno, borra su archivo en "
                  "este PR. Completa lo que falte (elenco, dirección, autor) si la fuente lo dice.", ""]
            for e in self.nuevos:
                l = self.lugares[e["lugar"]]
                r.append(f"- [ ] **{e['titulo']}** · {armar.FAMILIAS[e['familia']]} · {armar.rango(e)} · "
                         f"{l['nombre']} ({l['distrito']}) · {armar.precio(e)} — [fuente]({e['fuentes'][0]['url']}) · "
                         f"`datos/eventos/{e['id']}.json`")
        if self.lugares_nuevos:
            r += ["", "### Lugares nuevos (revisa nombre, dirección y tipo en `datos/lugares.json`)", ""]
            r += [f"- `{lid}`: {self.lugares[lid]['nombre']} · {self.lugares[lid]['distrito']}" for lid in self.lugares_nuevos]
        if self.fuentes_sumadas:
            r += ["", "### Fuentes nuevas para eventos que ya teníamos", ""]
            r += [f"- [{e['titulo']}]({sitio}/{e['id']}/)" for e in self.fuentes_sumadas]
        r += ["", f"Descartados por estar fuera de lo que cubrimos o ya pasados: {self.fuera}."]
        if self.errores:
            r += ["", "### Avisos", ""] + [f"- {x}" for x in self.errores]
        return "\n".join(r) + "\n"


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--resumen", type=Path, help="dónde escribir el resumen en Markdown (para el PR)")
    p.add_argument("--tope", type=int, default=30, help="páginas nuevas como mucho por corrida")
    a = p.parse_args(argv)
    robot = Robot(Cliente({enlima.DOMINIO}), tope=a.tope)
    robot.correr()
    texto = robot.resumen()
    if a.resumen:
        a.resumen.write_text(texto, encoding="utf-8")
    sys.stdout.buffer.write(texto.encode("utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
