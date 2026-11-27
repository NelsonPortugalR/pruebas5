"""Segunda pasada, sin enviar el formulario: carga la versión publicada de la landing y deja capturas."""
import json, pathlib, re, sys
from playwright.sync_api import sync_playwright

SITIO = "https://ollasarequipa.com"
OUT = pathlib.Path("resultado"); OUT.mkdir(exist_ok=True)
R = {"comprobaciones": [], "fallos": []}


def comprobar(cond, texto):
    R["comprobaciones"].append(("ok" if cond else "MAL") + " · " + texto)
    if not cond:
        R["fallos"].append(texto)
    print(("  ok  " if cond else "  MAL ") + texto)


MEDICION = re.compile(r"google-analytics\.com|googletagmanager\.com|doubleclick\.net|googleadservices\.com|google\.com/(pagead|ccm)|googlesyndication")
try:
    with sync_playwright() as p:
        b = p.chromium.launch()
        celular = dict(p.devices["Pixel 7"]); celular["viewport"] = {"width": 390, "height": 780}; celular["device_scale_factor"] = 2
        cx = b.new_context(locale="es-PE", **celular)
        cx.route(MEDICION, lambda r: r.abort())
        pg = cx.new_page()
        consola = []
        pg.on("pageerror", lambda e: consola.append("pageerror: %s" % e))
        r = pg.goto(SITIO + "/cotiza?ref=google/prueba&v=marca", wait_until="load")
        pg.evaluate("document.fonts.ready.then(()=>true)"); pg.wait_for_timeout(700)
        html = pg.content()
        comprobar(r.status == 200, "responde 200")
        comprobar('enterkeyhint="send"' in html and "Me interesa: " in html, "es la versión con los últimos ajustes")
        comprobar(pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), "sin desborde horizontal")
        pos = pg.evaluate("Math.round(document.getElementById('l-enviar').getBoundingClientRect().bottom)")
        comprobar(pos <= 780, "el botón de enviar se ve sin deslizar (termina en %d de 780 px)" % pos)
        alto = pg.evaluate("[...document.querySelectorAll('.seg span')].map(e=>Math.round(e.getBoundingClientRect().height))")
        comprobar(len(set(alto[:2])) == 1 and len(set(alto[2:])) == 1, "las casillas de cada fila miden lo mismo: %s" % alto)
        pg.screenshot(path=str(OUT / "vivo2-movil-1-portada.png"))
        # validación sin enviar: formulario vacío
        pg.click("#l-enviar"); pg.wait_for_timeout(200)
        comprobar(pg.is_visible("#m-nombre"), "vacío: pide el nombre y no envía")
        pg.evaluate("document.querySelector('.pasos').scrollIntoView()"); pg.wait_for_timeout(900)
        comprobar(pg.evaluate("document.getElementById('barra').classList.contains('ver')"), "al bajar aparece la barra fija")
        pg.screenshot(path=str(OUT / "vivo2-movil-2-pasos.png"))
        comprobar(not consola, "sin errores: %s" % consola[:3])
        cx.close(); b.close()
except Exception as e:  # noqa: BLE001
    comprobar(False, "la prueba se cortó: %r" % e)
(OUT / "resultado2.json").write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf-8")
sys.exit(1 if R["fallos"] else 0)
