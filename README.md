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
pruebas/                python -m unittest discover -s pruebas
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

## Publicar

1. `git push` aquí (a `main`).
2. `gh workflow run pages.yml -R duecaz/pe_apps`: el `pages.yml` de `pe_apps` (runner del NUC, sin git) baja el
   `.tar.gz` de `main` de este repo, corre `armar.py dist/teatro --base /teatro/` y publica todo dos.pe. También se
   publica solo cada vez que alguien sube algo a `pe_apps`.
3. Comprobar: `curl -s -o /dev/null -w '%{http_code}' https://dos.pe/teatro/` → 200.

## Fases

1. ✅ Esqueleto: diseño, portada, explorar, evento, lugares, archivo, `.ics`, 12 eventos reales a mano (17/12/2026).
2. Robot v1: cinco fuentes verificadas (JSON-LD/HTML), cola de revisión por Pull Request, cada 6 h.
3. Más fuentes, búsqueda de fuentes nuevas, IA con tope de costo.
4. Mapa, suscripciones `.ics` por familia, Telegram semanal, formulario «publica tu evento».
5. Dominio propio, quitar `noindex`.
