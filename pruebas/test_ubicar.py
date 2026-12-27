"""Pruebas de las coordenadas y el mapa, sin red (las respuestas de OSM son FICTICIAS)."""
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "robot"))
import armar  # noqa: E402
import ubicar  # noqa: E402


def res(nombre, lat, lon, display):
    return {"name": nombre, "lat": str(lat), "lon": str(lon), "display_name": display}


class Ubicar(unittest.TestCase):
    def test_prefiere_el_que_nombra_el_lugar_y_descarta_fuera_de_lima(self):
        lugares = {"sala": {"nombre": "Sala Prueba", "direccion": "Jr. Falso 123", "distrito": "Barranco"}}
        respuestas = [
            [res("Sala Prueba", -13.5, -71.9, "Sala Prueba, Cusco")],                     # fuera de Lima
            [res("", -12.14, -77.02, "Jirón Falso, Barranco, Lima")],                       # sólo la calle
            [res("Sala Prueba", -12.15, -77.021, "Sala Prueba, 123, Jirón Falso, Barranco")],
        ]
        preguntas = []

        def preguntar(q):
            preguntas.append(q)
            return respuestas[len(preguntas) - 1]
        hechos = ubicar.ubicar(lugares, preguntar=preguntar, dormir=lambda s: None)
        self.assertEqual(hechos, ["sala"])
        self.assertEqual(lugares["sala"]["coordenadas"], [-12.15, -77.021])
        self.assertEqual(lugares["sala"]["coord_precision"], "lugar")
        self.assertIn("Jirón Falso 123", preguntas[0])  # abreviaturas completas

    def test_solo_la_calle_queda_aproximada_y_no_se_repregunta(self):
        lugares = {"sala": {"nombre": "Otra", "direccion": "Av. Larga 9", "distrito": "Lima"},
                   "hecha": {"nombre": "Ya", "distrito": "Lima", "coordenadas": [-12.0, -77.0], "coord_fuente": "manual"}}
        ubicar.ubicar(lugares, preguntar=lambda q: [res("", -12.05, -77.04, "Avenida Larga, Lima")], dormir=lambda s: None)
        self.assertEqual(lugares["sala"]["coord_precision"], "calle")
        self.assertEqual(lugares["hecha"]["coordenadas"], [-12.0, -77.0])

    def test_respeta_el_tope_de_pedidos(self):
        lugares = {f"l{i}": {"nombre": f"L{i}", "distrito": "Lima"} for i in range(5)}
        n = []
        ubicar.ubicar(lugares, tope=2, preguntar=lambda q: n.append(q) or [], dormir=lambda s: None)
        self.assertEqual(len(n), 2)


class Mapa(unittest.TestCase):
    def test_bloque_de_ubicacion(self):
        exacta = {"nombre": "Teatro X", "direccion": "Av. Uno 1", "distrito": "Miraflores",
                  "coordenadas": [-12.12, -77.03], "coord_precision": "lugar"}
        html = armar.ubicacion(exacta)
        self.assertIn("openstreetmap.org/export/embed.html", html)
        self.assertIn("waze.com/ul?ll=-12.12,-77.03", html)
        self.assertNotIn("aproximada", html)
        self.assertIn("aproximada", armar.ubicacion({**exacta, "coord_precision": "calle"}))
        sin = armar.ubicacion({"nombre": "Y", "direccion": None, "distrito": "Lima"})
        self.assertIn("Todavía no tenemos este lugar en el mapa", sin)
        self.assertNotIn("<iframe", sin)

    def test_los_datos_del_mapa_no_cierran_el_script(self):
        lugares = {"a": {"nombre": "</script><b>", "distrito": "Lima", "coordenadas": [-12.0, -77.0]}}
        eventos = [{"id": "e", "titulo": "</script>", "familia": "teatro", "lugar": "a", "desde": "2027-01-01",
                    "fuentes": [{"url": "https://x.pe"}]}]
        self.assertNotIn("</script>", armar.pagina_mapa("/t/", eventos, lugares).split('id="datos-mapa">')[1][:-12])


if __name__ == "__main__":
    unittest.main()
