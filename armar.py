#!/usr/bin/env python3
"""Arma el sitio estático de la agenda cultural a partir de datos/.

Uso:  python3 armar.py <carpeta-de-salida> [--base /teatro/]

Sólo biblioteca estándar (el NUC no tiene pip). Valida los datos antes de escribir nada: si un evento está mal, falla
y dice cuál y por qué. El «hoy» lo decide el navegador (teatro.js), así el sitio no queda viejo entre armados.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import date, datetime, timedelta, timezone
from html import escape
from pathlib import Path
from urllib.parse import quote, urlencode

RAIZ = Path(__file__).resolve().parent
NOMBRE = "Lima Cultural"
LEMA = "Teatro, poesía, danza, música y arte en Lima"

FAMILIAS = {
    "teatro": "Teatro",
    "palabra": "Poesía y letras",
    "cuentacuentos": "Cuentacuentos",
    "danza": "Danza",
    "musica": "Música",
    "artes": "Artes visuales",
    "cine": "Cine",
    "festival": "Festivales",
}
PUBLICOS = {"adultos", "familiar", "ninos"}
ESTADOS = {"por_confirmar", "cancelado", "reprogramado", "agotado"}  # los demás se calculan por fecha
MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "set", "oct", "nov", "dic"]
MESES_LARGOS = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "setiembre", "octubre",
                "noviembre", "diciembre"]
DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
LIMA_UTC = timedelta(hours=5)  # Lima es UTC-5 todo el año (sin horario de verano)
DURACION = timedelta(hours=2)  # para el calendario, cuando la fuente no dice cuánto dura


class DatoMalo(Exception):
    pass


# ───────────────────────────── datos ─────────────────────────────

def _fecha(valor, campo, eid):
    try:
        return date.fromisoformat(valor)
    except (TypeError, ValueError):
        raise DatoMalo(f"{eid}: «{campo}» no es una fecha AAAA-MM-DD: {valor!r}")


def cargar(raiz: Path = RAIZ):
    lugares = json.loads((raiz / "datos/lugares.json").read_text(encoding="utf-8"))
    eventos = []
    for archivo in sorted((raiz / "datos/eventos").glob("*.json")):
        e = json.loads(archivo.read_text(encoding="utf-8"))
        validar(e, archivo.stem, lugares)
        eventos.append(e)
    return lugares, eventos


def validar(e: dict, nombre_archivo: str, lugares: dict):
    eid = e.get("id")
    if eid != nombre_archivo:
        raise DatoMalo(f"{nombre_archivo}.json: el «id» ({eid!r}) debe ser igual al nombre del archivo")
    for campo in ("titulo", "familia", "lugar", "fuentes"):
        if not e.get(campo):
            raise DatoMalo(f"{eid}: falta «{campo}»")
    if e["familia"] not in FAMILIAS:
        raise DatoMalo(f"{eid}: familia desconocida {e['familia']!r} (vale: {', '.join(FAMILIAS)})")
    if e["lugar"] not in lugares:
        raise DatoMalo(f"{eid}: el lugar {e['lugar']!r} no está en datos/lugares.json")
    if e.get("publico", "adultos") not in PUBLICOS:
        raise DatoMalo(f"{eid}: público desconocido {e['publico']!r}")
    if e.get("estado") and e["estado"] not in ESTADOS:
        raise DatoMalo(f"{eid}: estado desconocido {e['estado']!r}")
    for f in e["fuentes"]:
        if not str(f.get("url", "")).startswith("https://"):
            raise DatoMalo(f"{eid}: cada fuente necesita una url https://")
    desde = _fecha(e["desde"], "desde", eid) if e.get("desde") else None
    hasta = _fecha(e["hasta"], "hasta", eid) if e.get("hasta") else None
    if desde and hasta and hasta < desde:
        raise DatoMalo(f"{eid}: «hasta» es anterior a «desde»")
    if not (desde or e.get("permanente") or e.get("estado") == "por_confirmar"):
        raise DatoMalo(f"{eid}: sin «desde» tiene que ser «permanente» o estar «por_confirmar»")
    for fn in e.get("funciones", []):
        try:
            datetime.fromisoformat(fn)
        except ValueError:
            raise DatoMalo(f"{eid}: función con fecha-hora inválida {fn!r} (AAAA-MM-DDTHH:MM)")
    for campo in ("precio_min", "precio_max"):
        if e.get(campo) is not None and not isinstance(e[campo], (int, float)):
            raise DatoMalo(f"{eid}: «{campo}» debe ser un número (soles)")


# ───────────────────────────── formato ─────────────────────────────

def h(texto) -> str:
    return escape(str(texto), quote=True)


def fecha_corta(d: date) -> str:
    return f"{d.day} {MESES[d.month - 1]}"


def rango(e: dict) -> str:
    if e.get("permanente"):
        return "Exposición permanente"
    if not e.get("desde"):
        return e.get("nota_fechas") or "Fechas por confirmar"
    d = date.fromisoformat(e["desde"])
    a = date.fromisoformat(e["hasta"]) if e.get("hasta") else None
    if not a or a == d:
        return f"{DIAS[d.weekday()].capitalize()} {d.day} de {MESES_LARGOS[d.month - 1]} de {d.year}"
    if d.year != a.year:
        return f"{fecha_corta(d)} {d.year} – {fecha_corta(a)} {a.year}"
    return f"{fecha_corta(d)} – {fecha_corta(a)} {a.year}"


def funcion_larga(fn: str) -> str:
    t = datetime.fromisoformat(fn)
    return f"{DIAS[t.weekday()].capitalize()} {t.day} de {MESES_LARGOS[t.month - 1]}, {t:%H:%M}"


def precio(e: dict) -> str:
    if e.get("gratis"):
        return "Ingreso libre"
    lo, hi = e.get("precio_min"), e.get("precio_max")
    if lo is not None and hi is not None and hi != lo:
        return f"S/ {lo:g} – {hi:g}"
    if lo is not None:
        return f"Desde S/ {lo:g}"
    return "Precio por confirmar"


def familia_y_etiquetas(e: dict) -> str:
    partes = [FAMILIAS[e["familia"]]] + [t for t in e.get("etiquetas", [])[:2]]
    return " · ".join(partes)


def texto_busqueda(e: dict, lugar: dict) -> str:
    trozos = [e["titulo"], e.get("quien"), e.get("autor_obra"), e.get("direccion_artistica"), e.get("descripcion"),
              FAMILIAS[e["familia"]], lugar["nombre"], lugar["distrito"], *e.get("etiquetas", []), *e.get("elenco", [])]
    return " ".join(t for t in trozos if t).lower()


# ───────────────────────────── calendario ─────────────────────────────

def _utc(fn: str) -> datetime:
    return datetime.fromisoformat(fn) + LIMA_UTC


def ics(e: dict, lugar: dict, url: str) -> str:
    """Un .ics con una entrada por función; sin funciones, la temporada como días completos."""
    ahora = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    donde = ", ".join(x for x in (lugar["nombre"], lugar.get("direccion"), lugar["distrito"]) if x)

    def esc(s):
        return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")

    lineas = ["BEGIN:VCALENDAR", "VERSION:2.0", f"PRODID:-//{NOMBRE}//ES", "CALSCALE:GREGORIAN", "METHOD:PUBLISH"]
    bloques = []
    if e.get("funciones"):
        for i, fn in enumerate(e["funciones"]):
            ini = _utc(fn)
            bloques.append((f"{e['id']}-{i}", [f"DTSTART:{ini:%Y%m%dT%H%M%SZ}",
                                               f"DTEND:{ini + DURACION:%Y%m%dT%H%M%SZ}"]))
    elif e.get("desde"):
        d = date.fromisoformat(e["desde"])
        a = date.fromisoformat(e.get("hasta") or e["desde"]) + timedelta(days=1)
        bloques.append((e["id"], [f"DTSTART;VALUE=DATE:{d:%Y%m%d}", f"DTEND;VALUE=DATE:{a:%Y%m%d}"]))
    for uid, fechas in bloques:
        lineas += ["BEGIN:VEVENT", f"UID:{uid}@limacultural", f"DTSTAMP:{ahora}", *fechas,
                   f"SUMMARY:{esc(e['titulo'])}", f"LOCATION:{esc(donde)}",
                   f"DESCRIPTION:{esc((e.get('descripcion') or '') + ' ' + url)}", f"URL:{url}", "END:VEVENT"]
    lineas.append("END:VCALENDAR")
    return "".join(_plegar(l) + "\r\n" for l in lineas)


def _plegar(linea: str) -> str:
    """RFC 5545: líneas de 75 octetos como mucho; la continuación empieza con un espacio. No parte un carácter."""
    trozos, actual, limite = [], "", 75
    for ch in linea:
        if len((actual + ch).encode("utf-8")) > limite:
            trozos.append(actual)
            actual, limite = ch, 74  # el espacio inicial cuenta
        else:
            actual += ch
    trozos.append(actual)
    return "\r\n ".join(trozos)


def google_calendar(e: dict, lugar: dict, fn: str | None) -> str | None:
    if fn:
        ini = _utc(fn)
        fechas = f"{ini:%Y%m%dT%H%M%SZ}/{ini + DURACION:%Y%m%dT%H%M%SZ}"
    elif e.get("desde"):
        d = date.fromisoformat(e["desde"])
        a = date.fromisoformat(e.get("hasta") or e["desde"]) + timedelta(days=1)
        fechas = f"{d:%Y%m%d}/{a:%Y%m%d}"
    else:
        return None
    q = {"action": "TEMPLATE", "text": e["titulo"], "dates": fechas,
         "location": f"{lugar['nombre']}, {lugar['distrito']}, Lima", "ctz": "America/Lima"}
    return "https://calendar.google.com/calendar/render?" + urlencode(q)


def json_ld(e: dict, lugar: dict, url: str) -> dict:
    """schema.org/Event, para que Google lo entienda (cuando el sitio deje el modo privado)."""
    inicio = e["funciones"][0] if e.get("funciones") else e.get("desde")
    d = {
        "@context": "https://schema.org", "@type": "Event", "name": e["titulo"], "url": url,
        "eventAttendanceMode": "https://schema.org/OfflineEventAttendanceMode",
        "eventStatus": {"cancelado": "https://schema.org/EventCancelled",
                        "reprogramado": "https://schema.org/EventRescheduled"}.get(
            e.get("estado"), "https://schema.org/EventScheduled"),
        "location": {"@type": "Place", "name": lugar["nombre"],
                     "address": {"@type": "PostalAddress", "streetAddress": lugar.get("direccion") or "",
                                 "addressLocality": lugar["distrito"], "addressRegion": "Lima",
                                 "addressCountry": "PE"}},
    }
    if lugar.get("coordenadas"):
        d["location"]["geo"] = {"@type": "GeoCoordinates", "latitude": lugar["coordenadas"][0],
                                "longitude": lugar["coordenadas"][1]}
    if inicio:
        d["startDate"] = inicio + ("-05:00" if "T" in inicio else "")
    if e.get("hasta"):
        d["endDate"] = e["hasta"]
    if e.get("descripcion"):
        d["description"] = e["descripcion"]
    if e.get("elenco"):
        d["performer"] = [{"@type": "Person", "name": n} for n in e["elenco"]]
    if e.get("gratis") or e.get("precio_min") is not None:
        d["offers"] = {"@type": "Offer", "priceCurrency": "PEN", "price": 0 if e.get("gratis") else e["precio_min"]}
        if e.get("entradas_url"):
            d["offers"]["url"] = e["entradas_url"]
    return d


# ───────────────────────────── HTML ─────────────────────────────

def pagina(base: str, titulo: str, cuerpo: str, descripcion: str = LEMA, extra_head: str = "",
           activa: str = "") -> str:
    def nav(href, txt, clave):
        cur = ' aria-current="page"' if clave == activa else ""
        return f'<a href="{base}{href}"{cur}>{txt}</a>'

    return f"""<!DOCTYPE html>
<html lang="es-PE">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<title>{h(titulo)}</title>
<meta name="description" content="{h(descripcion)}">
<meta property="og:title" content="{h(titulo)}">
<meta property="og:description" content="{h(descripcion)}">
<meta name="theme-color" content="#7a1f2b">
<link rel="stylesheet" href="{base}estilos.css">
<script>try{{var t=localStorage.getItem('lc-tema');if(t)document.documentElement.dataset.tema=t}}catch(e){{}}</script>
{extra_head}
</head>
<body>
<a class="saltar" href="#principal">Ir al contenido</a>
<header class="cabecera">
  <div class="envoltura cabecera-fila">
    <a class="marca" href="{base}"><span class="marca-nombre">{NOMBRE}</span><span class="marca-lema">{LEMA}</span></a>
    <nav class="menu" aria-label="Secciones">
      {nav("", "Inicio", "inicio")}{nav("explorar/", "Explorar", "explorar")}{nav("lugares/", "Lugares", "lugares")}{nav("mapa/", "Mapa", "mapa")}{nav("archivo/", "Archivo", "archivo")}
      <button class="tema" type="button" aria-label="Cambiar entre modo claro y oscuro" title="Claro / oscuro">◐</button>
    </nav>
  </div>
</header>
<main id="principal" class="envoltura">
{cuerpo}
</main>
<footer class="pie">
  <div class="envoltura">
    <p>{NOMBRE} reúne lo que publican teatros, museos, centros culturales y la prensa. Cada evento enlaza a su fuente:
    confirma allí antes de ir. ¿Falta algo o hay un error? Escríbenos.</p>
  </div>
</footer>
<script src="{base}teatro.js" defer></script>
<script src="/version.js" defer></script>
</body>
</html>
"""


def tarjeta(base: str, e: dict, lugar: dict) -> str:
    attrs = {
        "data-id": e["id"], "data-familia": e["familia"], "data-desde": e.get("desde") or "",
        "data-hasta": e.get("hasta") or "", "data-funciones": " ".join(e.get("funciones", [])),
        "data-gratis": "1" if e.get("gratis") else "0", "data-ninos": "1" if e.get("publico") in ("ninos", "familiar") else "0",
        "data-distrito": lugar["distrito"], "data-permanente": "1" if e.get("permanente") else "0",
        "data-estado": e.get("estado") or "", "data-expo": "1" if e.get("exposicion") else "0",
        "data-parcial": "1" if e.get("funciones_parciales") else "0", "data-texto": texto_busqueda(e, lugar),
    }
    a = " ".join(f'{k}="{h(v)}"' for k, v in attrs.items())
    quien = f'<p class="t-quien">{h(e["quien"])}</p>' if e.get("quien") else ""
    estado = '<span class="sello">Por confirmar</span>' if e.get("estado") == "por_confirmar" else ""
    return f"""<article class="tarjeta f-{e['familia']}" {a}>
  <a class="t-enlace" href="{base}evento/{e['id']}/">
    <p class="t-familia">{h(familia_y_etiquetas(e))}</p>
    <h3 class="t-titulo">{h(e['titulo'])}</h3>
    {quien}
    <p class="t-cuando">{h(rango(e))} {estado}</p>
    <p class="t-donde">{h(lugar['nombre'])} · {h(lugar['distrito'])}</p>
    <p class="t-precio">{h(precio(e))}</p>
  </a>
  <button class="guardar" type="button" data-guardar="{h(e['id'])}" aria-pressed="false" aria-label="Guardar «{h(e['titulo'])}»">☆</button>
</article>"""


def rejilla(base, eventos, lugares, clase="rejilla"):
    return f'<div class="{clase}">' + "\n".join(tarjeta(base, e, lugares[e["lugar"]]) for e in eventos) + "</div>"


def orden(e):
    return (e.get("desde") or "9999", e["titulo"])


def portada(base, eventos, lugares) -> str:
    secciones = [
        ("hoy", "Hoy", "Funciones de hoy y lo que está abierto."),
        ("semana", "Esta semana", "Los próximos siete días."),
        ("cartel", "En cartel", "Temporadas y exposiciones abiertas ahora."),
        ("pronto", "Próximamente", "Estrenos y fechas por venir."),
        ("gratis", "Ingreso libre", ""),
        ("ninos", "Para niños y familias", "Cuentacuentos, ballet, conciertos y más."),
        ("guardados", "Tus guardados", "Lo que marcaste con ☆, en este navegador."),
    ]
    html_sec = "\n".join(
        f'<section class="seccion" data-seccion="{k}" hidden><header class="seccion-cab"><h2>{t}</h2>'
        f'{f"<p>{d}</p>" if d else ""}</header><div class="rejilla"></div></section>' for k, t, d in secciones)
    familias = "".join(f'<a class="chip f-{k}" href="{base}explorar/?familia={k}">{v}</a>' for k, v in FAMILIAS.items())
    return f"""
<section class="portada-cab">
  <p class="sobretitulo">Agenda cultural · Lima Metropolitana</p>
  <h1 class="titular">El telón sube <em>esta noche</em>.</h1>
  <p class="entradilla">Teatro, poesía, cuentacuentos, ballet, música y galerías: lo que pasa en Lima, reunido en un
  solo programa, con el enlace a cada fuente.</p>
  <nav class="chips" aria-label="Familias">{familias}</nav>
</section>
{html_sec}
<section class="seccion" data-seccion="todo">
  <header class="seccion-cab"><h2>Toda la cartelera</h2></header>
  {rejilla(base, sorted(eventos, key=orden), lugares)}
</section>
"""


def explorar(base, eventos, lugares) -> str:
    distritos = sorted({lugares[e["lugar"]]["distrito"] for e in eventos})
    op_fam = "".join(f'<option value="{k}">{v}</option>' for k, v in FAMILIAS.items())
    op_dis = "".join(f'<option value="{h(d)}">{h(d)}</option>' for d in distritos)
    return f"""
<h1 class="titulo-pagina">Explorar</h1>
<form class="filtros" role="search" onsubmit="return false">
  <label class="f-texto">Buscar<input type="search" name="q" placeholder="Obra, autor, lugar, artista…" autocomplete="off"></label>
  <label>Familia<select name="familia"><option value="">Todas</option>{op_fam}</select></label>
  <label>Cuándo<select name="cuando">
    <option value="">Desde hoy</option><option value="hoy">Hoy</option><option value="semana">Próximos 7 días</option>
    <option value="mes">Próximos 30 días</option><option value="todo">Todo, también lo pasado</option></select></label>
  <label>Distrito<select name="distrito"><option value="">Toda Lima</option>{op_dis}</select></label>
  <label class="caja"><input type="checkbox" name="gratis" value="1"> Ingreso libre</label>
  <label class="caja"><input type="checkbox" name="ninos" value="1"> Para niños</label>
</form>
<p class="contador" aria-live="polite"></p>
{rejilla(base, sorted(eventos, key=orden), lugares, "rejilla filtrable")}
<p class="vacio" hidden>Nada coincide. Prueba con menos filtros.</p>
"""


def direccion_de(lugar: dict) -> str:
    return ", ".join(x for x in (lugar.get("direccion"), lugar["distrito"]) if x)


def ubicacion(lugar: dict) -> str:
    """La dirección, un mapa de OpenStreetMap y los enlaces para llegar (Google Maps, Waze, OSM)."""
    direccion = direccion_de(lugar)
    como = f'<p class="u-como">{h(lugar["como_llegar"])}</p>' if lugar.get("como_llegar") else ""
    if not lugar.get("coordenadas"):
        g = "https://www.google.com/maps/search/?api=1&query=" + quote(f"{lugar['nombre']}, {direccion}, Lima")
        return (f'<section class="ubicacion"><h2>Ubicación</h2><p class="u-direccion">{h(direccion)}</p>{como}'
                f'<p class="u-enlaces"><a class="boton" href="{g}" rel="noopener" target="_blank">Buscar en Google Maps</a></p>'
                f'<p class="u-aviso">Todavía no tenemos este lugar en el mapa.</p></section>')
    lat, lon = lugar["coordenadas"]
    d = 0.0035
    caja = f"{lon - d:.6f},{lat - d * .75:.6f},{lon + d:.6f},{lat + d * .75:.6f}"
    embed = f"https://www.openstreetmap.org/export/embed.html?bbox={caja}&layer=mapnik&marker={lat},{lon}"
    exacta = lugar.get("coord_precision") in ("lugar", "numero")
    destino = quote(f"{lugar['nombre']}, {direccion}, Lima") if exacta else f"{lat},{lon}"
    enlaces = [
        ("Cómo llegar (Google Maps)", f"https://www.google.com/maps/dir/?api=1&destination={destino}", "principal"),
        ("Waze", f"https://waze.com/ul?ll={lat},{lon}&navigate=yes", ""),
        ("OpenStreetMap", f"https://www.openstreetmap.org/?mlat={lat}&mlon={lon}#map=18/{lat}/{lon}", ""),
    ]
    botones = "".join(f'<a class="boton {c}" href="{h(u)}" rel="noopener" target="_blank">{n}</a>' for n, u, c in enlaces)
    aviso = "" if exacta else ('<p class="u-aviso">Ubicación aproximada: el mapa conoce la calle, no el número. '
                               'Guíate por la dirección.</p>')
    return f"""<section class="ubicacion">
  <h2>Ubicación</h2>
  <p class="u-direccion"><strong>{h(lugar['nombre'])}</strong><br>{h(direccion)}</p>{como}
  <iframe class="u-mapa" title="Mapa: {h(lugar['nombre'])}" src="{h(embed)}" loading="lazy" referrerpolicy="strict-origin-when-cross-origin"></iframe>
  {aviso}
  <p class="u-enlaces">{botones}</p>
  <p class="u-credito">Mapa © colaboradores de <a href="https://www.openstreetmap.org/copyright" rel="noopener" target="_blank">OpenStreetMap</a></p>
</section>"""


def detalle(base, sitio, e, lugar) -> tuple[str, str]:
    url = f"{sitio}{base}evento/{e['id']}/"
    filas = []

    def fila(nombre, valor):
        if valor:
            filas.append(f"<dt>{nombre}</dt><dd>{valor}</dd>")

    fila("Obra de", h(e.get("autor_obra") or ""))
    fila("Dirección", h(e.get("direccion_artistica") or ""))
    fila("Con", h(", ".join(e.get("elenco", []))))
    fila("Cuándo", h(rango(e)))
    if e.get("funciones"):
        lista = "".join(f'<li data-funcion="{fn}">{h(funcion_larga(fn))}</li>' for fn in e["funciones"])
        fila("Funciones", f'<ul class="funciones">{lista}</ul>')
    fila("Horario", h(e.get("horario") or ""))
    fila("Dónde", f'<a href="{base}lugar/{e["lugar"]}/">{h(lugar["nombre"])}</a><br>{h(direccion_de(lugar))}'
                  ' · <a href="#ubicacion">Ver en el mapa</a>')
    fila("Precio", h(precio(e)))
    fila("Público", {"ninos": "Niños", "familiar": "Toda la familia", "adultos": ""}.get(e.get("publico", "adultos")))

    botones = []
    if e.get("entradas_url"):
        botones.append(f'<a class="boton principal" href="{h(e["entradas_url"])}" rel="noopener" target="_blank">'
                       f'Entradas · {h(e.get("entradas_texto") or "sitio oficial")}</a>')
    if e.get("desde"):
        botones.append(f'<a class="boton" href="{base}evento/{e["id"]}/evento.ics" download>Añadir al calendario</a>')
        g = google_calendar(e, lugar, e["funciones"][0] if e.get("funciones") else None)
        if g:
            botones.append(f'<a class="boton" href="{h(g)}" rel="noopener" target="_blank" data-gcal>Google Calendar</a>')
    wa = "https://wa.me/?text=" + quote(f"{e['titulo']} — {rango(e)}, {lugar['nombre']}. {url}")
    botones.append(f'<a class="boton" href="{wa}" rel="noopener" target="_blank">Compartir por WhatsApp</a>')
    botones.append(f'<button class="boton guardar-grande" type="button" data-guardar="{e["id"]}" aria-pressed="false">☆ Guardar</button>')

    fuentes = "".join(
        f'<li><a href="{h(f["url"])}" rel="noopener" target="_blank">{h(f.get("medio") or f["url"])}</a>'
        + (f' · publicado el {date.fromisoformat(f["publicado"]):%d/%m/%Y}' if f.get("publicado") else "")
        + f' · revisado el {date.fromisoformat(f["visto"]):%d/%m/%Y}</li>' for f in e["fuentes"])
    sello = '<p class="sello grande">Fechas por confirmar</p>' if e.get("estado") == "por_confirmar" else ""
    quien = f'<p class="d-quien">{h(e["quien"])}</p>' if e.get("quien") else ""
    cuerpo = f"""
<article class="detalle f-{e['familia']}" data-id="{e['id']}" data-desde="{e.get('desde') or ''}" data-hasta="{e.get('hasta') or ''}" data-permanente="{'1' if e.get('permanente') else '0'}">
  <p class="t-familia"><a href="{base}explorar/?familia={e['familia']}">{h(FAMILIAS[e['familia']])}</a>{''.join(' · ' + h(t) for t in e.get('etiquetas', []))}</p>
  <h1 class="d-titulo">{h(e['titulo'])}</h1>
  {quien}
  {sello}
  <p class="aviso-pasado" hidden>Este evento ya terminó. Queda en el archivo.</p>
  <div class="d-cuerpo">
    <div>
      {f'<p class="d-descripcion">{h(e["descripcion"])}</p>' if e.get("descripcion") else ""}
      <dl class="ficha">{''.join(filas)}</dl>
      <div class="acciones">{''.join(botones)}</div>
      <div id="ubicacion">{ubicacion(lugar)}</div>
    </div>
    <aside class="fuentes">
      <h2>Fuentes</h2>
      <ul>{fuentes}</ul>
      <p class="nota">Los datos vienen de estas fuentes. Si algo no aparece, es porque no lo publicaron: confirma
      allí antes de ir.</p>
    </aside>
  </div>
</article>"""
    ld = f'<script type="application/ld+json">{json.dumps(json_ld(e, lugar, url), ensure_ascii=False)}</script>'
    return cuerpo, ld


def pagina_lugar(base, lid, lugar, eventos, lugares) -> str:
    propios = sorted([e for e in eventos if e["lugar"] == lid], key=orden)
    web = f' · <a href="{h(lugar["web"])}" rel="noopener" target="_blank">Sitio oficial</a>' if lugar.get("web") else ""
    return f"""
<p class="t-familia">{h(lugar['tipo'].capitalize())}</p>
<h1 class="titulo-pagina">{h(lugar['nombre'])}</h1>
<p class="entradilla">{h(direccion_de(lugar))}{web}</p>
<div class="lugar-ubicacion">{ubicacion(lugar)}</div>
<h2 class="subtitulo">En cartel</h2>
{rejilla(base, propios, lugares, "rejilla filtrable solo-vigentes")}
<p class="vacio" hidden>Ahora no tenemos nada en cartel aquí. Lo anterior está en el <a href="{base}archivo/">archivo</a>.</p>
"""


def pagina_lugares(base, lugares, eventos) -> str:
    cuenta = {}
    for e in eventos:
        cuenta[e["lugar"]] = cuenta.get(e["lugar"], 0) + 1
    filas = "".join(
        f'<li><a href="{base}lugar/{lid}/"><strong>{h(l["nombre"])}</strong></a>'
        f'<span>{h(l["distrito"])} · {cuenta.get(lid, 0)} en la agenda</span></li>'
        for lid, l in sorted(lugares.items(), key=lambda kv: kv[1]["nombre"]))
    return f'<h1 class="titulo-pagina">Lugares</h1><ul class="lista-lugares">{filas}</ul>'


def datos_mapa(base, eventos, lugares) -> dict:
    """Lo que necesita el mapa: lugares con coordenadas y sus eventos (las fechas, para decidir en el navegador)."""
    con = {lid: l for lid, l in lugares.items() if l.get("coordenadas")}
    return {
        "base": base,
        "lugares": {lid: {"nombre": l["nombre"], "direccion": direccion_de(l), "coordenadas": l["coordenadas"],
                          "aprox": l.get("coord_precision") not in ("lugar", "numero")} for lid, l in con.items()},
        "eventos": [{"id": e["id"], "titulo": e["titulo"], "familia": e["familia"], "lugar": e["lugar"],
                     "rango": rango(e), "desde": e.get("desde") or "", "hasta": e.get("hasta") or e.get("desde") or "",
                     "funciones": [f[:10] for f in e.get("funciones", [])], "permanente": bool(e.get("permanente")),
                     "sinFecha": not e.get("desde") and not e.get("permanente")}
                    for e in sorted(eventos, key=orden) if e["lugar"] in con],
    }


def pagina_mapa(base, eventos, lugares) -> str:
    datos = json.dumps(datos_mapa(base, eventos, lugares), ensure_ascii=False).replace("</", "<\\/")
    sin = [l["nombre"] for l in lugares.values() if not l.get("coordenadas")]
    aviso = f'<p class="u-aviso">Sin ubicar todavía: {h(", ".join(sin))}.</p>' if sin else ""
    familias = "".join(f'<span class="leyenda f-{k}"><i></i>{v}</span>' for k, v in FAMILIAS.items())
    return f"""
<h1 class="titulo-pagina">Mapa cultural</h1>
<p class="entradilla">Los lugares con algo en cartel. Toca un punto para ver qué hay y cómo llegar.</p>
<label class="caja-mapa"><input type="checkbox" id="mapa-todos"> Mostrar también los lugares sin nada en cartel ahora</label>
<div id="mapa" class="mapa-grande" role="region" aria-label="Mapa de lugares culturales de Lima">
  <noscript><p>El mapa necesita JavaScript. La lista de lugares está en <a href="{base}lugares/">Lugares</a>.</p></noscript>
</div>
<p class="leyendas">{familias}</p>
{aviso}
<script type="application/json" id="datos-mapa">{datos}</script>
"""


def archivo(base, eventos, lugares) -> str:
    return f"""
<h1 class="titulo-pagina">Archivo</h1>
<p class="entradilla">Lo que ya pasó. Nada se borra: aquí queda la memoria de la cartelera.</p>
{rejilla(base, sorted(eventos, key=orden, reverse=True), lugares, "rejilla filtrable solo-pasados")}
<p class="vacio" hidden>Todavía no hay nada en el archivo.</p>
"""


# ───────────────────────────── armado ─────────────────────────────

def escribir(ruta: Path, texto: str):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(texto, encoding="utf-8", newline="\n")


def armar(salida: Path, base: str = "/teatro/", sitio: str = "https://dos.pe", raiz: Path = RAIZ):
    lugares, eventos = cargar(raiz)
    if salida.exists():
        shutil.rmtree(salida)
    salida.mkdir(parents=True)
    for estatico in (raiz / "sitio").iterdir():
        if estatico.is_dir():
            shutil.copytree(estatico, salida / estatico.name)
        else:
            shutil.copy2(estatico, salida / estatico.name)

    escribir(salida / "index.html", pagina(base, f"{NOMBRE} · {LEMA}", portada(base, eventos, lugares), activa="inicio"))
    escribir(salida / "explorar/index.html",
             pagina(base, f"Explorar · {NOMBRE}", explorar(base, eventos, lugares), activa="explorar"))
    escribir(salida / "lugares/index.html",
             pagina(base, f"Lugares · {NOMBRE}", pagina_lugares(base, lugares, eventos), activa="lugares"))
    leaflet = (f'<link rel="stylesheet" href="{base}leaflet/leaflet.css">'
               f'<script src="{base}leaflet/leaflet.js" defer></script>')
    escribir(salida / "mapa/index.html",
             pagina(base, f"Mapa · {NOMBRE}", pagina_mapa(base, eventos, lugares), extra_head=leaflet, activa="mapa"))
    escribir(salida / "archivo/index.html",
             pagina(base, f"Archivo · {NOMBRE}", archivo(base, eventos, lugares), activa="archivo"))
    for e in eventos:
        lugar = lugares[e["lugar"]]
        cuerpo, ld = detalle(base, sitio, e, lugar)
        desc = f"{rango(e)} · {lugar['nombre']}. {e.get('descripcion') or ''}"[:160]
        escribir(salida / f"evento/{e['id']}/index.html",
                 pagina(base, f"{e['titulo']} · {NOMBRE}", cuerpo, desc, ld))
        if e.get("desde"):
            escribir(salida / f"evento/{e['id']}/evento.ics", ics(e, lugar, f"{sitio}{base}evento/{e['id']}/"))
    for lid, lugar in lugares.items():
        escribir(salida / f"lugar/{lid}/index.html",
                 pagina(base, f"{lugar['nombre']} · {NOMBRE}", pagina_lugar(base, lid, lugar, eventos, lugares)))
    # los datos, para quien los quiera usar (y para el robot de la fase 2)
    escribir(salida / "eventos.json", json.dumps({"lugares": lugares, "eventos": eventos}, ensure_ascii=False))
    return len(eventos)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("salida", type=Path)
    p.add_argument("--base", default="/teatro/", help="ruta del sitio, con / al principio y al final")
    p.add_argument("--sitio", default="https://dos.pe", help="dominio, para los enlaces absolutos")
    a = p.parse_args(argv)
    if not (a.base.startswith("/") and a.base.endswith("/")):
        p.error("--base debe empezar y terminar con /")
    try:
        n = armar(a.salida, a.base, a.sitio.rstrip("/"))
    except DatoMalo as err:
        print(f"Datos con errores: {err}", file=sys.stderr)
        return 1
    print(f"{n} eventos en {a.salida}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
