"""Pedir páginas con cortesía y sin sorpresas: sólo https, sólo los dominios de las fuentes, robots.txt, espera
entre pedidos (la mayor entre la nuestra y su Crawl-delay), reintentos con espera creciente y un tope de tamaño."""
from __future__ import annotations

import time
import urllib.error
import urllib.request
import urllib.robotparser
from urllib.parse import urlsplit

AGENTE = "LimaCulturalBot/0.1 (+https://dos.pe/teatro/)"
TOPE = 3 * 1024 * 1024  # 3 MB por página
TIEMPO = 25  # segundos por pedido


class Prohibido(Exception):
    """La url no es de una fuente permitida, o su robots.txt no la deja leer."""


class Cliente:
    def __init__(self, dominios: set[str], espera: float = 10.0, dormir=time.sleep, abrir=urllib.request.urlopen):
        self.dominios = dominios
        self.espera = espera
        self._dormir, self._abrir = dormir, abrir
        self._robots: dict[str, urllib.robotparser.RobotFileParser] = {}
        self._ultimo: dict[str, float] = {}
        self.pedidos = 0

    def _revisar(self, url: str) -> str:
        p = urlsplit(url)
        if p.scheme != "https" or p.hostname not in self.dominios or p.port not in (None, 443) or p.username:
            raise Prohibido(f"fuera de las fuentes permitidas: {url}")
        return p.hostname

    def _robots_de(self, host: str) -> urllib.robotparser.RobotFileParser:
        if host not in self._robots:
            rp = urllib.robotparser.RobotFileParser()
            try:
                rp.parse(self._bajar(f"https://{host}/robots.txt", host).splitlines())
            except urllib.error.HTTPError as e:
                if e.code >= 500:
                    raise
                rp.parse([])  # sin robots.txt (404): todo permitido
            self._robots[host] = rp
        return self._robots[host]

    def _turno(self, host: str):
        demora, rp = self.espera, self._robots.get(host)
        if rp:
            demora = max(demora, float(rp.crawl_delay(AGENTE) or 0))
        falta = self._ultimo.get(host, 0) + demora - time.monotonic()
        if falta > 0:
            self._dormir(falta)
        self._ultimo[host] = time.monotonic()

    def _bajar(self, url: str, host: str) -> str:
        for intento in range(4):
            self._turno(host)
            try:
                pedido = urllib.request.Request(url, headers={"User-Agent": AGENTE, "Accept-Language": "es-PE,es"})
                with self._abrir(pedido, timeout=TIEMPO) as r:
                    self.pedidos += 1
                    self._revisar(r.geturl())  # una redirección no puede llevarnos fuera de las fuentes
                    datos = r.read(TOPE + 1)
                    if len(datos) > TOPE:
                        raise Prohibido(f"página demasiado grande: {url}")
                    return datos.decode(r.headers.get_content_charset() or "utf-8", errors="replace")
            except urllib.error.HTTPError as e:
                if e.code < 500 and e.code != 429:
                    raise
                ultimo = e
            except (urllib.error.URLError, TimeoutError) as e:
                ultimo = e
            self._dormir(2 ** (intento + 1))
        raise ultimo

    def leer(self, url: str) -> str:
        host = self._revisar(url)
        if not self._robots_de(host).can_fetch(AGENTE, url):
            raise Prohibido(f"robots.txt no lo permite: {url}")
        return self._bajar(url, host)
