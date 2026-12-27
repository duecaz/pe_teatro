# WEBteatro — Lima Cultural (agenda cultural de Lima)

Teatro, poesía, cuentacuentos, danza, música, artes visuales y cine en Lima, en un solo programa y con el enlace a
cada fuente. El plan completo (qué es, reglas, fases) está en [`PROMPT.md`](PROMPT.md).

- **Carpeta:** `D:\claude\WEBteatro` · **Repo:** `duecaz/pe_teatro` (público desde el 26/12/2026: sin claves ni secretos)
- **En línea (provisional):** https://dos.pe/teatro/ — lo publica el `pages.yml` de `duecaz/pe_apps`, que trae este
  repo y lo arma en `dist/teatro` (ver «Publicar»). Modo privado: `noindex` y el `robots.txt` de dos.pe bloquea todo.
- **Nombre provisional:** «Lima Cultural» (constante `NOMBRE` en `armar.py`).

## Cómo funciona

```
datos/lugares.json      los espacios (teatros, museos, centros culturales)
datos/eventos/<id>.json un archivo por evento; el nombre del archivo es su id
armar.py                valida los datos y genera el sitio estático (sólo Python estándar)
sitio/                  estilos.css y teatro.js, se copian tal cual
robot/                  el robot: robot.py (orquesta), enlima.py (adaptador), red.py (pedidos con cortesía),
                        visto.json (cada url ya vista y qué se decidió)
pruebas/                python -m unittest discover -s pruebas (páginas de prueba FICTICIAS en pruebas/fixtures)
```

- **Sin build de Node, sin servidor, sin base de datos.** `armar.py` escribe HTML ya renderizado (sirve sin
  JavaScript y Google lo lee), con JSON-LD `schema.org/Event` en cada evento y su `.ics`.
- **El «hoy» lo decide el navegador** (`teatro.js`, hora de Lima): las secciones Hoy / Esta semana / En cartel /
  Próximamente y lo que pasa al archivo se calculan al abrir la página, así el sitio no queda viejo entre armados.
- **Guardados y tema** en `localStorage` del visitante. Sin cuentas.
- **Nada se borra:** lo pasado sigue en `datos/` y se ve en `/archivo/`.

## Agregar o corregir un evento

1. Copiar un archivo de `datos/eventos/` con el nuevo id (minúsculas y guiones, con el año: `hamlet-la-plaza-2027`).
2. Campos: `titulo`, `familia` (teatro, palabra, cuentacuentos, danza, musica, artes, cine, festival), `lugar` (una
   clave de `lugares.json`), `desde`/`hasta` (AAAA-MM-DD), `funciones` (AAAA-MM-DDTHH:MM, hora de Lima), `fuentes`
   (url https, medio, publicado, visto). Opcionales: `quien`, `autor_obra`, `direccion_artistica`, `elenco`,
   `descripcion` (resumen propio, no copiar la nota), `horario`, `precio_min`/`precio_max` (soles), `gratis`,
   `publico` (adultos, familiar, ninos), `entradas_url`/`entradas_texto`, `etiquetas`, `estado` (`por_confirmar`,
   `cancelado`, `reprogramado`, `agotado`), `exposicion` (abierta todos los días del rango), `funciones_parciales`
   (la temporada tiene más funciones que las listadas), `permanente`.
3. **Nada inventado:** lo que la fuente no dice no se pone. Sin fechas → `"estado": "por_confirmar"`.
4. `python armar.py vista/teatro --base /teatro/` (en Git Bash: `MSYS_NO_PATHCONV=1` delante) y
   `python -m http.server 8790 --directory vista` → http://127.0.0.1:8790/teatro/
5. `python -m unittest discover -s pruebas`, commit y push.

## Direcciones y mapa

- Cada lugar de `datos/lugares.json` tiene `direccion`, `distrito` y `coordenadas` [lat, lon]. Las pone
  `python robot/ubicar.py` con Nominatim (OpenStreetMap): sólo a los lugares que no las tienen, 1 pedido por segundo y
  10 como mucho por corrida, como piden sus reglas; el robot lo corre solo para los lugares nuevos.
- `coord_precision`: `lugar` (OSM conoce el lugar), `numero` (acierta el número) o `calle` (sólo la calle: la web
  dice «ubicación aproximada»). `coord_osm` es lo que encontró, para revisarlo. Para corregir un punto a mano:
  cambiar `coordenadas` y poner `"coord_fuente": "manual"` y `"coord_precision": "lugar"`; no se vuelve a pisar.
- La página de cada evento y de cada lugar muestra la dirección, un mapa de OSM y botones para llegar (Google Maps,
  Waze, OSM). `/mapa/` reúne todos los lugares con algo en cartel (Leaflet 1.9.4 copiado en `sitio/leaflet/`,
  sha256 de leaflet.js `20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo=`, el que publica leafletjs.com).

## El robot (fase 2)

- `.github/workflows/robot.yml` corre **cada 6 h** (a los :17) en las máquinas de GitHub (gratis: el repo es público).
- Fuente v1: **enlima.pe** (secciones teatro, exposiciones, niños, cine, conciertos, otros). Respeta su `robots.txt`
  (Crawl-delay 10: espera 10 s entre pedidos), se presenta como `LimaCulturalBot/0.1 (+https://dos.pe/teatro/)`, sólo
  abre https de los dominios de las fuentes y nunca una página que ya vio (`robot/visto.json`).
- Decide la familia por la categoría y palabras clave; deja fuera stand-up, fiestas, rock/pop y lo ya pasado. La
  descripción es sólo la primera oración de la fuente (un adelanto con enlace, no la nota).
- Lo nuevo llega en **un** Pull Request, rama `robot/propuestas`, con la lista para revisar:
  **aceptar el PR = publicar** (dos.pe se rearma solo cada 6 h, a los :47). **Descartar uno = borrar su archivo en el
  PR** (su url ya queda en `visto.json` y no vuelve). Si un evento ya existía (mismo lugar, título parecido, fechas que se
  cruzan) sólo se le suma la fuente.
- Lugares nuevos: entran a `datos/lugares.json` con `"tipo": "por confirmar"`; revisa nombre y dirección en el PR.
- Correr a mano: `gh workflow run robot.yml -R duecaz/pe_teatro`; en local, sobre una copia: `python robot/robot.py`.
- Agregar otra fuente = otro adaptador como `enlima.py` (`LISTADOS`, `enlaces`, `leer`, `a_evento`) y su dominio en
  `Cliente` dentro de `robot.py`.

## Publicar

1. `git push` aquí (a `main`).
2. `gh workflow run pages.yml -R duecaz/pe_apps`: el `pages.yml` de `pe_apps` (runner del NUC, sin git) baja el
   `.tar.gz` de `main` de este repo, corre `armar.py dist/teatro --base /teatro/` y publica todo dos.pe. También se
   publica solo cada vez que alguien sube algo a `pe_apps`.
3. Comprobar: `curl -s -o /dev/null -w '%{http_code}' https://dos.pe/teatro/` → 200.

## Fases

1. ✅ Esqueleto: diseño, portada, explorar, evento, lugares, archivo, `.ics`, 12 eventos reales a mano (17/12/2026);
   22 con la cartelera de enero (26/12/2026).
2. ◐ Robot v1 (26/12/2026): enlima.pe, revisión por Pull Request cada 6 h. Faltan más fuentes propias (teatros, MALI,
   Casa de la Literatura…), idealmente cinco.
3. Más fuentes, búsqueda de fuentes nuevas, IA con tope de costo.
4. ◐ Mapa (26/12/2026). Faltan: suscripciones `.ics` por familia, Telegram semanal, formulario «publica tu evento».
5. Dominio propio, quitar `noindex`.
