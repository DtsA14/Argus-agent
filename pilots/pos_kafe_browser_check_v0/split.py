import json, os, signal, sys
sys.path.insert(0, ".")
import check as c
from playwright.sync_api import sync_playwright
out = {}
for name, port, patched in (("baseline", 18763, False), ("patched", 18764, True)):
    tree = c.build(name + "2", patched); srv = c.serve(tree, port)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(args=["--no-sandbox"])
            for vname, w, h in c.VIEWS[:4]:
                ctx = b.new_context(viewport={"width": w, "height": h}); pg = ctx.new_page()
                pg.goto(f"http://127.0.0.1:{port}/", wait_until="networkidle"); pg.fill("#username", "kasir"); pg.fill("input[type=password]", "kasir123"); pg.click("button[type=submit]")
                pg.wait_for_load_state("networkidle"); pg.goto(f"http://127.0.0.1:{port}/kasir", wait_until="networkidle"); pg.wait_for_selector(".kartu-produk")
                out[f"{name}/{vname}"] = pg.evaluate("""() => { const s = document.querySelector('main.split'); const kids = [...s.children].map(e => {const r = e.getBoundingClientRect(); return {tag: e.tagName.toLowerCase() + (e.className ? '.' + String(e.className).split(' ')[0] : ''), x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height), right: Math.round(r.right)}}); const cs = getComputedStyle(s); return {display: cs.display, cols: cs.gridTemplateColumns, kids, scrollW: document.documentElement.scrollWidth, clientW: document.documentElement.clientWidth}; }""")
                ctx.close()
            b.close()
    finally:
        os.killpg(srv.pid, signal.SIGTERM)
print(json.dumps(out, indent=1))
