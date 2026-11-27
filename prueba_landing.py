"""Prueba en vivo de https://ollasarequipa.com/cotiza con Chromium: carga, variantes, envío real del formulario y capturas."""
import json, pathlib, re, sys
from urllib.parse import unquote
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
        cx.route(MEDICION, lambda r: r.abort())   # la prueba no cuenta como visita ni como contacto en Google
        pg = cx.new_page()
        consola, rpc = [], {}
        pg.on("console", lambda m: consola.append(m.text) if m.type == "error" and "ERR_FAILED" not in m.text else None)
        pg.on("pageerror", lambda e: consola.append("pageerror: %s" % e))

        def al_responder(resp):
            if "/rest/v1/rpc/web_lead_nuevo" in resp.url:
                rpc["estado"] = resp.status
                try:
                    rpc["json"] = resp.json()
                except Exception as e:  # noqa: BLE001
                    rpc["json"] = str(e)
        pg.on("response", al_responder)
        r = pg.goto(SITIO + "/cotiza?ref=google/prueba&v=precios", wait_until="load")
        comprobar(r.status == 200 and pg.url.startswith(SITIO + "/cotiza"), "la página responde 200 en %s" % pg.url)
        comprobar("noindex" in (pg.get_attribute('meta[name="robots"]', "content") or ""), "lleva noindex")
        pg.evaluate("document.fonts.ready.then(()=>true)"); pg.wait_for_timeout(600)
        comprobar(pg.evaluate("document.fonts.check('700 20px Fraunces') && document.fonts.check('600 16px \"Hanken Grotesk\"')"), "cargan las dos tipografías")
        h1 = pg.evaluate("[...document.querySelectorAll('h1')].filter(e=>getComputedStyle(e).display!=='none').map(e=>e.textContent)")
        comprobar(h1 == ["Precios de Rena Ware en Arequipa"], "titular de la variante: %s" % h1)
        comprobar(pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), "sin desborde horizontal")
        comprobar(pg.evaluate("[...document.images].filter(i=>i.complete&&i.naturalWidth===0).length") == 0, "ninguna imagen rota")
        pos = pg.evaluate("Math.round(document.getElementById('l-enviar').getBoundingClientRect().bottom)")
        comprobar(pos <= 780, "el botón de enviar se ve sin deslizar (termina en %d de 780 px)" % pos)
        pg.screenshot(path=str(OUT / "vivo-movil-1-portada.png"))
        # envío real con datos de prueba
        pg.fill("#l-nombre", "prueba de la web")
        pg.fill("#l-cel", "900 000 009")
        pg.click("#l-enviar")
        try:
            pg.wait_for_selector("#gracias:not([hidden]), #l-error:not([hidden])", timeout=20000)
        except Exception:  # noqa: BLE001
            pass
        pg.wait_for_timeout(400)
        R["rpc"] = rpc
        comprobar(rpc.get("estado") == 200 and isinstance(rpc.get("json"), dict) and rpc["json"].get("ok") is True, "la base responde al formulario: %s" % rpc)
        cod = (rpc.get("json") or {}).get("codigo") if isinstance(rpc.get("json"), dict) else None
        comprobar(bool(cod) and re.fullmatch(r"WEB-\d{4,}", cod or "") is not None, "devuelve un código: %s" % cod)
        vis = pg.is_visible("#gracias")
        comprobar(vis and "Recibido, Prueba." in pg.inner_text("#gracias") and "900 000 009" in pg.inner_text("#gracias") and (cod or "x") in pg.inner_text("#gracias"), "aparece la confirmación con nombre, número y código")
        wa = unquote(pg.get_attribute("#g-wa", "href") or "")
        comprobar("phone=51935253801" in wa and "(Ref: google/prueba)" in wa and (cod or "x") in wa, "el WhatsApp de la confirmación lleva el código y la referencia")
        pg.screenshot(path=str(OUT / "vivo-movil-2-gracias.png"))
        comprobar(not consola, "sin errores en la consola: %s" % consola[:3])
        # el resto de la página
        pg.evaluate("document.querySelector('.esps').scrollIntoView()"); pg.wait_for_timeout(900)
        pg.screenshot(path=str(OUT / "vivo-movil-3-especiales.png"))
        pg.evaluate("document.querySelector('.prods').scrollIntoView()"); pg.wait_for_timeout(900)
        comprobar(pg.evaluate("[...document.images].filter(i=>i.complete&&i.naturalWidth===0).length") == 0, "ninguna imagen rota al bajar")
        pg.screenshot(path=str(OUT / "vivo-movil-4-productos.png"))
        cx.close()
        # no está enlazada ni en el sitemap; vista de computadora
        cx = b.new_context(viewport={"width": 1280, "height": 800}, locale="es-PE")
        cx.route(MEDICION, lambda r: r.abort())
        pg = cx.new_page()
        comprobar("/cotiza<" not in pg.request.get(SITIO + "/sitemap.xml").text(), "no está en el sitemap")
        comprobar('href="/cotiza' not in pg.request.get(SITIO + "/").text(), "el inicio no la enlaza")
        pg.goto(SITIO + "/cotiza?ref=google/marca", wait_until="load")
        pg.evaluate("document.fonts.ready.then(()=>true)"); pg.wait_for_timeout(600)
        pg.screenshot(path=str(OUT / "vivo-compu-1-portada.png"))
        comprobar(pg.evaluate("document.documentElement.dataset.v") == "marca", "computadora: variante de marca")
        cx.close()
        b.close()
except Exception as e:  # noqa: BLE001
    comprobar(False, "la prueba se cortó: %r" % e)

(OUT / "resultado.json").write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf-8")
print("\n%d comprobaciones, %d mal" % (len(R["comprobaciones"]), len(R["fallos"])))
sys.exit(1 if R["fallos"] else 0)
