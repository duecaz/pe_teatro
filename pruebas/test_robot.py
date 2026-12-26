"""Pruebas del robot sin red: las páginas son FICTICIAS (pruebas/fixtures) o cadenas escritas aquí."""
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "robot"))
import enlima  # noqa: E402
import robot  # noqa: E402
from red import Cliente, Prohibido  # noqa: E402

PAGINA = (RAIZ / "pruebas/fixtures/enlima-evento.html").read_text(encoding="utf-8")


class Enlima(unittest.TestCase):
    def test_lee_los_campos(self):
        raw = enlima.leer(PAGINA)
        self.assertEqual(raw["titulo"], "Hamlet de prueba")
        self.assertEqual(raw["categoria"], "Artes Escénicas")
        self.assertEqual(raw["lugar"], "Teatro La Plaza")
        self.assertEqual(raw["distrito"], "Miraflores")
        self.assertNotIn("alert", raw["cuerpo"])  # los scripts no pasan

    def test_enlaces_sin_repetir(self):
        self.assertEqual(enlima.enlaces(PAGINA), ["https://enlima.pe/agenda-cultural/artes-escenicas/hamlet-de-prueba",
                                                  "https://enlima.pe/agenda-cultural/exposicion/otra-cosa"])

    def test_a_evento(self):
        e = enlima.a_evento(enlima.leer(PAGINA), "https://enlima.pe/x")
        self.assertEqual((e["familia"], e["desde"], e["hasta"]), ("teatro", "2027-01-15", "2027-02-28"))
        self.assertEqual((e["precio_min"], e["precio_max"]), (30, 90))
        self.assertEqual(e["descripcion"], "Una versión de prueba de la tragedia de Shakespeare.")  # sólo la 1.ª oración

    def test_familias(self):
        def fam(cat, titulo, cuerpo=""):
            return enlima.familia({"categoria": cat, "titulo": titulo, "cuerpo": cuerpo})
        self.assertEqual(fam("Artes Escénicas", "El lago de los cisnes", "Ballet clásico"), "danza")
        self.assertEqual(fam("Niños", "Cuentacuentos en el parque"), "cuentacuentos")
        self.assertEqual(fam("Exposición", "Pinturas"), "artes")
        self.assertEqual(fam("Música", "Concierto de la Orquesta Sinfónica"), "musica")
        self.assertIsNone(fam("Música", "Festival de rock indie"))
        self.assertIsNone(fam("Artes Escénicas", "Stand-up de prueba"))
        self.assertEqual(fam("Otros", "Recital de poesía"), "palabra")
        self.assertIsNone(fam("Otros", "Feria gastronómica"))

    def test_precios_y_fechas(self):
        self.assertEqual(enlima.precio("Ingreso libre"), {"gratis": True})
        self.assertEqual(enlima.precio("S/. 7.50 a S/. 40.00"), {"precio_min": 7.5, "precio_max": 40})
        self.assertEqual(enlima.precio("S/ 35"), {"precio_min": 35})
        self.assertEqual(enlima.precio(""), {})
        self.assertEqual(enlima.fechas("Sábado 02.01.2027"), ("2027-01-02", "2027-01-02"))
        self.assertEqual(enlima.fechas("sin fecha"), (None, None))


class Respuesta(io.BytesIO):
    def __init__(self, url, cuerpo):
        super().__init__(cuerpo.encode())
        self._url = url
        self.headers = type("H", (), {"get_content_charset": lambda self: "utf-8"})()

    def geturl(self):
        return self._url

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def cliente(paginas: dict, redirigir: dict | None = None):
    def abrir(pedido, timeout):
        url = pedido.full_url
        return Respuesta((redirigir or {}).get(url, url), paginas.get(url, ""))
    return Cliente({"enlima.pe"}, espera=0, dormir=lambda s: None, abrir=abrir)


class Red(unittest.TestCase):
    def test_solo_https_y_dominios_de_las_fuentes(self):
        c = cliente({})
        for url in ("http://enlima.pe/x", "https://otro.pe/x", "https://enlima.pe:8080/x", "https://u@enlima.pe/x",
                    "file:///etc/passwd", "https://169.254.169.254/"):
            with self.subTest(url), self.assertRaises(Prohibido):
                c.leer(url)

    def test_robots_txt_manda(self):
        c = cliente({"https://enlima.pe/robots.txt": "User-agent: *\nDisallow: /admin/\n", "https://enlima.pe/ok": "bien"})
        self.assertEqual(c.leer("https://enlima.pe/ok"), "bien")
        with self.assertRaises(Prohibido):
            c.leer("https://enlima.pe/admin/x")

    def test_una_redireccion_no_saca_de_la_fuente(self):
        c = cliente({}, {"https://enlima.pe/x": "https://malo.example/x"})
        with self.assertRaises(Prohibido):
            c.leer("https://enlima.pe/x")


class RobotCompleto(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        shutil.copytree(RAIZ / "datos", self.tmp / "datos")
        (self.tmp / "robot").mkdir()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def correr(self, paginas):
        r = robot.Robot(cliente(paginas), raiz=self.tmp, hoy="2026-12-26")
        r.correr()
        return r

    def test_propone_nuevo_y_no_repite(self):
        listado = '<a href="/agenda-cultural/artes-escenicas/hamlet-de-prueba">x</a>'
        paginas = {u: listado for u in enlima.LISTADOS}
        paginas["https://enlima.pe/agenda-cultural/artes-escenicas/hamlet-de-prueba"] = PAGINA
        r = self.correr(paginas)
        self.assertEqual([e["id"] for e in r.nuevos], ["hamlet-de-prueba-2027"])
        e = json.loads((self.tmp / "datos/eventos/hamlet-de-prueba-2027.json").read_text(encoding="utf-8"))
        self.assertEqual(e["lugar"], "teatro-la-plaza")  # reconoce el lugar que ya teníamos
        self.assertIn("Hamlet de prueba", r.resumen())
        # la segunda corrida ya no abre la página ni la vuelve a proponer
        r2 = self.correr(paginas)
        self.assertEqual(r2.nuevos, [])

    def test_lo_que_ya_teniamos_suma_fuente(self):
        url = "https://enlima.pe/agenda-cultural/exposicion/herencias-invertidas-exposicion-colectiva-0"
        pagina = PAGINA.replace("Hamlet de prueba", "Herencias Invertidas: exposición colectiva") \
            .replace("Artes Escénicas", "Exposición").replace("Teatro La Plaza", "Crisis Galeria") \
            .replace("Del 15.01.2027 al 28.02.2027", "Del 20.11.2026 al 15.01.2027")
        paginas = {u: f'<a href="{url}">x</a>' for u in enlima.LISTADOS}
        paginas[url] = pagina
        r = self.correr(paginas)
        self.assertEqual(r.nuevos, [])
        self.assertEqual([e["id"] for e in r.fuentes_sumadas], ["herencias-invertidas-2026"])

    def test_lugar_nuevo_y_lo_pasado(self):
        u1 = "https://enlima.pe/agenda-cultural/artes-escenicas/nueva"
        u2 = "https://enlima.pe/agenda-cultural/artes-escenicas/vieja"
        paginas = {u: f'<a href="{u1}">a</a><a href="{u2}">b</a>' for u in enlima.LISTADOS}
        paginas[u1] = PAGINA.replace("Teatro La Plaza", "Sala Nueva de Prueba").replace("Centro Comercial Larcomar", "Jr. Prueba 1")
        paginas[u2] = PAGINA.replace("Del 15.01.2027 al 28.02.2027", "01.12.2026")
        r = self.correr(paginas)
        self.assertEqual(r.lugares_nuevos, ["sala-nueva-de-prueba"])
        self.assertEqual(r.fuera, 1)
        visto = json.loads((self.tmp / "robot/visto.json").read_text(encoding="utf-8"))
        self.assertEqual(visto[u2]["resultado"], "pasado")


if __name__ == "__main__":
    unittest.main()
