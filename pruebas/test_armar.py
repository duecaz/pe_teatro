"""Pruebas del armado. Correr:  python -m unittest discover -s pruebas

Los eventos de prueba (FICTICIOS, sólo para estas pruebas) se escriben en una carpeta temporal; los datos reales de
datos/ se validan aparte, tal como están.
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
import armar  # noqa: E402

LUGARES = {"sala-prueba": {"nombre": "Sala de Prueba", "direccion": "Calle Falsa 123", "distrito": "Miraflores",
                           "tipo": "teatro", "web": None}}


def evento(**extra):
    e = {"id": "prueba", "titulo": "Obra de prueba (ficticia)", "familia": "teatro", "lugar": "sala-prueba",
         "desde": "2027-01-10", "hasta": "2027-01-20",
         "fuentes": [{"url": "https://ejemplo.pe/nota", "medio": "Ejemplo", "visto": "2026-12-17"}]}
    e.update(extra)
    return e


class Validar(unittest.TestCase):
    def test_los_datos_reales_son_validos(self):
        lugares, eventos = armar.cargar(RAIZ)
        self.assertGreaterEqual(len(eventos), 10)
        for e in eventos:
            self.assertTrue(e["fuentes"], e["id"])

    def test_evento_bueno_pasa(self):
        armar.validar(evento(), "prueba", LUGARES)

    def test_errores_que_se_atajan(self):
        casos = {
            "id distinto": (evento(id="otro"), "id"),
            "sin fuentes": (evento(fuentes=[]), "fuentes"),
            "fuente http": (evento(fuentes=[{"url": "http://x.pe", "visto": "2026-12-17"}]), "https"),
            "familia rara": (evento(familia="standup"), "familia"),
            "lugar que no existe": (evento(lugar="nada"), "lugar"),
            "fechas al revés": (evento(desde="2027-02-01", hasta="2027-01-01"), "anterior"),
            "fecha mala": (evento(desde="10/01/2027"), "AAAA-MM-DD"),
            "sin fecha ni estado": (evento(desde=None, hasta=None), "permanente"),
            "función mala": (evento(funciones=["2027-01-10 8pm"]), "función"),
            "precio texto": (evento(precio_min="20"), "número"),
        }
        for nombre, (e, pista) in casos.items():
            with self.subTest(nombre):
                with self.assertRaisesRegex(armar.DatoMalo, pista):
                    armar.validar(e, "prueba", LUGARES)

    def test_por_confirmar_sin_fechas_es_valido(self):
        armar.validar(evento(desde=None, hasta=None, estado="por_confirmar"), "prueba", LUGARES)


class Formato(unittest.TestCase):
    def test_rango(self):
        self.assertEqual(armar.rango(evento()), "10 ene – 20 ene 2027")
        self.assertEqual(armar.rango(evento(desde="2026-12-14", hasta="2027-01-10")), "14 dic 2026 – 10 ene 2027")
        self.assertEqual(armar.rango(evento(desde="2026-12-10", hasta="2026-12-10")), "Jueves 10 de diciembre de 2026")
        self.assertEqual(armar.rango(evento(permanente=True)), "Exposición permanente")

    def test_precio(self):
        self.assertEqual(armar.precio(evento(gratis=True)), "Ingreso libre")
        self.assertEqual(armar.precio(evento(precio_min=20)), "Desde S/ 20")
        self.assertEqual(armar.precio(evento(precio_min=20, precio_max=80)), "S/ 20 – 80")
        self.assertEqual(armar.precio(evento()), "Precio por confirmar")

    def test_html_escapa(self):
        html = armar.tarjeta("/t/", evento(titulo='<script>alert(1)</script>'), LUGARES["sala-prueba"])
        self.assertNotIn("<script>alert", html)


class Calendario(unittest.TestCase):
    def test_funcion_en_hora_de_lima(self):
        texto = armar.ics(evento(funciones=["2027-01-10T20:00"]), LUGARES["sala-prueba"], "https://dos.pe/x/")
        self.assertIn("DTSTART:20270111T010000Z", texto)  # 20:00 en Lima = 01:00 UTC del día siguiente
        self.assertTrue(texto.endswith("END:VCALENDAR\r\n"))

    def test_temporada_sin_funciones_va_por_dias(self):
        texto = armar.ics(evento(), LUGARES["sala-prueba"], "https://dos.pe/x/")
        self.assertIn("DTSTART;VALUE=DATE:20270110", texto)
        self.assertIn("DTEND;VALUE=DATE:20270121", texto)  # el final es exclusivo

    def test_lineas_plegadas(self):
        texto = armar.ics(evento(descripcion="ñ" * 200), LUGARES["sala-prueba"], "https://dos.pe/x/")
        for linea in texto.split("\r\n"):
            self.assertLessEqual(len(linea.encode("utf-8")), 75)


class Armado(unittest.TestCase):
    def test_arma_todas_las_paginas(self):
        with tempfile.TemporaryDirectory() as tmp:
            salida = Path(tmp) / "teatro"
            n = armar.armar(salida, "/teatro/", "https://dos.pe")
            _, eventos = armar.cargar(RAIZ)
            self.assertEqual(n, len(eventos))
            for e in eventos:
                pagina = (salida / f"evento/{e['id']}/index.html").read_text(encoding="utf-8")
                self.assertIn('"@type": "Event"', pagina)
                self.assertIn("/version.js", pagina)  # dos.pe exige la versión al pie
            for nombre in ("index.html", "explorar/index.html", "lugares/index.html", "archivo/index.html",
                           "estilos.css", "teatro.js", "eventos.json"):
                self.assertTrue((salida / nombre).exists(), nombre)
            # ningún enlace relativo «../carpeta/»: el armado de dos.pe los toma por carpetas de la raíz
            for html in salida.rglob("index.html"):
                self.assertNotIn('href="../', html.read_text(encoding="utf-8"), html)
            json.loads((salida / "eventos.json").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
