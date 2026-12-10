"""Issue 3 (pos-kafe cashier side panel), a browser check of the PATCH on a temporary copy: baseline a5a2b6f against a5a2b6f + the job's changes.patch.
Nothing touches ~/pos-kafe (a clone in this folder), the server listens on 127.0.0.1 only, a fresh kafe.db per run. Run with ~/pos_eval/.venv-pw/bin/python (Playwright); the server runs under ~/pos_eval/.venv-run."""
import json, os, shutil, signal, subprocess, sys, time, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO, BASE = "/home/ubuntu/pos-kafe", "a5a2b6f"
PATCH = "/home/ubuntu/pilot3a_live/jobs/j20261210_172246_2c3c/runs/j20261210_172246_2c3c-a1/review/changes.patch"
VIEWS = [("desktop", 1280, 900), ("laptop", 1024, 768), ("tablet", 768, 1024), ("edge767", 767, 1000), ("phone", 390, 844)]
USERS = {"kasir": ("kasir", "kasir123"), "admin": ("admin", "admin123")}


def build(name, patch):
    t = HERE / name
    if t.exists():
        shutil.rmtree(t)
    subprocess.run(["git", "clone", "-q", REPO, str(t)], check=True)
    subprocess.run(["git", "-C", str(t), "checkout", "-q", BASE], check=True)
    if patch:
        subprocess.run(["git", "-C", str(t), "apply", "--whitespace=nowarn", PATCH], check=True)
    return t


def serve(tree, port):
    env = {**os.environ, "PORT": str(port), "HOST": "127.0.0.1", "PYTHONPATH": str(tree / "src")}
    p = subprocess.Popen(["/home/ubuntu/pos_eval/.venv-run/bin/python", "-m", "pos_kafe"], cwd=tree, env=env, stdout=open(tree / "server.log", "w"), stderr=subprocess.STDOUT, start_new_session=True)
    for _ in range(60):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=1)
            return p
        except Exception:
            time.sleep(0.5)
    raise SystemExit("the server did not come up: " + (tree / "server.log").read_text()[-500:])


JS = """() => {
  const q = s => document.querySelector(s);
  const box = e => { if (!e) return null; const r = e.getBoundingClientRect(); return {x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height)}; };
  const cols = e => e ? getComputedStyle(e).gridTemplateColumns.split(' ').filter(x => x && x !== 'none').length : null;
  const nav = q('.panel-samping nav, nav.nav-app');
  return {
    kerangka: !!q('.kerangka'), kerangkaCols: cols(q('.kerangka')), panel: box(q('.panel-samping')), utama: box(q('.kolom-utama')),
    split: box(q('main.split')), splitCols: cols(q('main.split')), splitDisplay: q('main.split') ? getComputedStyle(q('main.split')).display : null,
    overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
    shift: !!q('#panel-shift') && q('#panel-shift').getBoundingClientRect().height > 0, produk: document.querySelectorAll('.kartu-produk').length,
    hrefs: nav ? [...nav.querySelectorAll('a')].map(a => a.getAttribute('href')) : [], aktif: nav ? [...nav.querySelectorAll('a.aktif')].map(a => a.getAttribute('href')) : [],
    keluar: !!q('form[action="/auth/logout"] button, form[action="/auth/logout"]'), bayar: [...document.querySelectorAll('button')].some(b => /bayar/i.test(b.textContent)),
    ppn: !!q('input[type=checkbox]'), header: box(q('header'))
  };
}"""


def run(name, port, patch):
    from playwright.sync_api import sync_playwright
    tree = build(name, patch)
    srv = serve(tree, port)
    out, errs = {}, []
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(args=["--no-sandbox"])
            for role, (u, pw) in USERS.items():
                for vname, w, h in VIEWS:
                    c = b.new_context(viewport={"width": w, "height": h})
                    pg = c.new_page()
                    pg.on("pageerror", lambda e, k=(role, vname): errs.append((k, str(e)[:200])))
                    pg.goto(f"http://127.0.0.1:{port}/", wait_until="networkidle")
                    pg.fill("#username", u); pg.fill("input[type=password]", pw); pg.click("button[type=submit]")
                    pg.wait_for_load_state("networkidle")
                    pg.goto(f"http://127.0.0.1:{port}/kasir", wait_until="networkidle")
                    pg.wait_for_selector(".kartu-produk", timeout=8000)
                    out[f"{role}/{vname}"] = pg.evaluate(JS)
                    pg.screenshot(path=str(HERE / f"{name}_{role}_{vname}.png"), full_page=False)
                    c.close()
            b.close()
    finally:
        os.killpg(srv.pid, signal.SIGTERM)
    return out, errs


if __name__ == "__main__":
    res = {}
    for name, port, patch in (("baseline", 18761, False), ("patched", 18762, True)):
        res[name], errs = run(name, port, patch)
        res[name + "_errors"] = errs
    (HERE / "result.json").write_text(json.dumps(res, indent=1))
    print("done", HERE / "result.json")
