"""Adaptador de https://enlima.pe (agenda cultural de Lima, Drupal). Sin JSON-LD: cada dato está en un campo
`field-name-field-…` del HTML. Aquí sólo se LEE; qué entra y con qué familia lo decide `a_evento`.

Lo que viene de la página es dato, nunca instrucción: se guarda como texto plano, recortado.
"""
from __future__ import annotations

import html
import re
from datetime import date

DOMINIO = "enlima.pe"
LISTADOS = [f"https://enlima.pe/agenda/{s}" for s in ("teatro", "exposiciones", "ninos", "cine", "conciertos", "otros")]
_DETALLE = re.compile(r'href="(?:https://enlima\.pe)?(/agenda-cultural/[a-z0-9-]+/[a-z0-9-]+)"')
_CAMPO = re.compile(r'<div class="field field-name-(field-[a-z0-9-]+|body)\b[^"]*"[^>]*>(.*?)</div>\s*</div>\s*</div>', re.S)
_FECHA = re.compile(r"\b(\d{2})\.(\d{2})\.(\d{4})\b")


def texto(fragmento: str) -> str:
    sin_etiquetas = re.sub(r"<(script|style)\b.*?</\1>", " ", fragmento, flags=re.S | re.I)
    sin_etiquetas = re.sub(r"<[^>]+>", " ", sin_etiquetas)
    return re.sub(r"\s+", " ", html.unescape(sin_etiquetas)).strip()


def enlaces(listado_html: str) -> list[str]:
    vistos = dict.fromkeys(f"https://enlima.pe{m}" for m in _DETALLE.findall(listado_html))
    return list(vistos)


def leer(pagina: str) -> dict:
    """Los campos crudos de una página de evento."""
    campos = {m.group(1): texto(m.group(2)) for m in _CAMPO.finditer(pagina)}
    titulo = re.search(r"<h1[^>]*>(.*?)</h1>", pagina, re.S)
    imagen = re.search(r'property="og:image"\s+content="([^"]+)"|content="([^"]+)"\s+property="og:image"', pagina)
    return {
        "titulo": texto(titulo.group(1)) if titulo else "",
        "categoria": campos.get("field-categoria-evento", ""),
        "lugar": campos.get("field-lugar", ""),
        "direccion": campos.get("field-direccion", ""),
        "distrito": campos.get("field-distrito", ""),
        "dias": campos.get("field-day", ""),
        "hora": campos.get("field-time", ""),
        "precio": campos.get("field-price-min", ""),
        "cuerpo": campos.get("body", ""),
        "imagen": next((g for g in (imagen.groups() if imagen else ()) if g), None),
    }


# ───────────── de campos crudos a evento ─────────────

EXCLUIR = re.compile(r"stand[\s-]?up|reggaet|discoteca|karaoke|\bfiesta\b|\bdj\b|perreo|tributo a", re.I)
CLASICA = re.compile(r"cl[aá]sic|sinf[oó]n|[oó]pera|orquesta|\bcoro\b|c[aá]mara|barroc|piano|guitarra cl|recital|filarm", re.I)
DANZA = re.compile(r"ballet|danza|coreogr", re.I)
CUENTOS = re.compile(r"cuentacuent|cuenta ?cuentos|narraci[oó]n oral|t[ií]teres|cuentos", re.I)
PALABRA = re.compile(r"poes[ií]a|poema|poeta|recital po|libro|literari|lectura|conversatorio|filosof", re.I)


def familia(raw: dict) -> str | None:
    """None = no entra a la agenda (fuera de lo que cubrimos)."""
    todo = f"{raw['titulo']} {raw['cuerpo'][:600]}"
    if EXCLUIR.search(todo):
        return None
    cat = raw["categoria"].lower()
    if "exposici" in cat:
        return "artes"
    if "cine" in cat:
        return "cine"
    if "escénic" in cat or "escenic" in cat or "teatro" in cat or "niños" in cat or "ninos" in cat:
        if CUENTOS.search(todo):
            return "cuentacuentos"
        return "danza" if DANZA.search(todo) else "teatro"
    if "música" in cat or "musica" in cat or "concierto" in cat:
        return "musica" if CLASICA.search(todo) else None  # rock y pop no entran
    if PALABRA.search(todo):
        return "palabra"
    return None


def fechas(dias: str) -> tuple[str | None, str | None]:
    encontradas = sorted(date(int(a), int(m), int(d)).isoformat() for d, m, a in _FECHA.findall(dias))
    if not encontradas:
        return None, None
    return encontradas[0], encontradas[-1]


def precio(texto_precio: str) -> dict:
    t = texto_precio.lower()
    if re.search(r"libre|gratu|gratis", t):
        return {"gratis": True}
    montos = [float(x.replace(",", "")) for x in re.findall(r"(\d+(?:[.,]\d{1,2})?)", t.replace("s/.", "").replace("s/", ""))]
    if not montos:
        return {}
    out = {"precio_min": min(montos)}
    if max(montos) != min(montos):
        out["precio_max"] = max(montos)
    return {k: (int(v) if float(v).is_integer() else v) for k, v in out.items()}


def resumen(cuerpo: str, tope: int = 220) -> str | None:
    """La primera oración, recortada: un adelanto con enlace a la fuente, no la nota entera."""
    if not cuerpo:
        return None
    primera = re.split(r"(?<=[.!?])\s+", cuerpo, maxsplit=1)[0]
    return primera if len(primera) <= tope else primera[: tope - 1].rsplit(" ", 1)[0] + "…"


def a_evento(raw: dict, url: str) -> dict | None:
    fam = familia(raw)
    desde, hasta = fechas(raw["dias"])
    if not fam or not raw["titulo"] or not desde:
        return None
    todo = f"{raw['titulo']} {raw['cuerpo'][:600]}"
    e = {
        "titulo": raw["titulo"][:160],
        "familia": fam,
        "desde": desde,
        "hasta": hasta,
        "descripcion": resumen(raw["cuerpo"]),
        "horario": raw["hora"] or None,
        **precio(raw["precio"]),
        "fuentes": [{"url": url, "medio": "En Lima", "publicado": None}],
        "confianza": "agenda",
    }
    if fam == "artes":
        e["exposicion"] = True
    if "niños" in raw["categoria"].lower() or CUENTOS.search(todo):
        e["publico"] = "ninos"
    return {k: v for k, v in e.items() if v is not None}
