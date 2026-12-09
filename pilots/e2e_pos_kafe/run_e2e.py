"""Browser end-to-end check of pos-kafe (Playwright + Chromium), written by Claude outside Argus (2026-12-09).

Why it exists: three defects of pos-kafe were found only by a real server or a real browser, never by the model-written tests (a promo switch that answered 200 and stored nothing; a CSS
rule that never matched its table; a cashier cart that showed the promo only after payment). Argus's sandbox has no browser, so this runs on the host.

    python run_e2e.py --app ~/pos-kafe                       # starts the app on a temp database, 127.0.0.1, a free port
    python run_e2e.py --base http://127.0.0.1:8765 --user admin --password-env POS_PASSWORD   # an app that is already running (never put a password on the command line)

Exit code 0 when every check passes. Screenshots go to --shots (default ./shots). The app is started with `create_app(db)` of the checkout given by --app (the code under test is the checkout, as it is).
Needs: playwright with its chromium (`playwright install chromium`), and the app's own dependencies (fastapi, uvicorn). Chromium is started with --no-sandbox (this server's user namespaces are restricted)."""
import argparse
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

SERVER = """
import sys
sys.path.insert(0, {src!r})
import uvicorn
from pos_kafe.auth import seed_users
from pos_kafe.db import connect_db, init_db, seed_demo
from pos_kafe.web import create_app
c = connect_db({db!r}); init_db(c); seed_demo(c); seed_users(c); c.close()
uvicorn.run(create_app({db!r}), host="127.0.0.1", port={port}, log_level="warning")
"""
GREEN, RED = "rgb(4, 120, 87)", "rgb(185, 28, 28)"
results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail != "" else ""), flush=True)


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def start_app(app_dir, python):
    port, db = free_port(), os.path.join(tempfile.mkdtemp(prefix="pos-e2e-"), "kafe.db")
    proc = subprocess.Popen([python, "-c", SERVER.format(src=str(Path(app_dir).expanduser() / "src"), db=db, port=port)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    base = f"http://127.0.0.1:{port}"
    for _ in range(60):
        try:
            urllib.request.urlopen(base + "/", timeout=1)
            return proc, base
        except Exception:
            time.sleep(0.25)
    proc.kill()
    raise SystemExit("the app did not start: " + (proc.stdout.read().decode(errors="replace")[:500] if proc.stdout else ""))


def color(pg, selector):
    return pg.eval_on_selector(selector, "e => getComputedStyle(e).color")


def scenarios(pg, base, user, password, shots):
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("dialog", lambda d: d.accept())
    # login
    pg.goto(base + "/", wait_until="networkidle")
    pg.fill("#username", user)
    pg.fill("input[type=password]", password)
    pg.click("button[type=submit]")
    pg.wait_for_load_state("networkidle")
    # products: add, edit (low-stock badge goes away), delete
    pg.goto(base + "/produk", wait_until="networkidle")
    pg.wait_for_selector("#isi-produk tr")
    check("the product table is filled", pg.locator("#isi-produk tr").count() > 0)
    pg.click("#tombol-tambah")
    for sel, val in (("#produk-nama", "Zebra Uji"), ("#produk-sku", "E2E-1"), ("#produk-harga", "12500"), ("#produk-modal", "7000"), ("#produk-stok", "3")):
        pg.fill(sel, val)
    pg.click("#form-produk button[type=submit]")
    pg.wait_for_timeout(800)
    row = pg.locator("#isi-produk tr", has_text="Zebra Uji")
    check("a new product shows, with the low-stock badge (3 < 5)", row.count() == 1 and "Menipis" in row.inner_text())
    row.get_by_text("Ubah").click()
    pg.fill("#produk-stok", "20")
    pg.click("#form-produk button[type=submit]")
    pg.wait_for_timeout(800)
    check("after the edit the badge is gone", "Menipis" not in pg.locator("#isi-produk tr", has_text="Zebra Uji").inner_text())
    pg.reload(wait_until="networkidle")
    check("the product survives a reload (it was stored)", pg.locator("#isi-produk tr", has_text="Zebra Uji").count() == 1)
    pg.locator("#isi-produk tr", has_text="Zebra Uji").get_by_text("Hapus").click()
    pg.wait_for_timeout(800)
    pg.reload(wait_until="networkidle")
    check("a deleted product stays deleted after a reload", pg.locator("#isi-produk tr", has_text="Zebra Uji").count() == 0)
    # categories: add, with edit and delete buttons
    n0 = pg.locator("#daftar-kategori li").count()
    pg.fill("#nama-kategori", "Roti E2E")
    pg.click("#form-kategori button[type=submit]")
    pg.wait_for_timeout(800)
    check("a category is added and has Ubah and Hapus", pg.locator("#daftar-kategori li").count() == n0 + 1 and pg.locator("#daftar-kategori li").get_by_text("Hapus").count() > 0)
    # stock: a receipt and a count; the change column is green when up and red when down (the colour rule must match the table)
    pg.select_option("#stok-produk", index=0)
    pg.select_option("#stok-jenis", index=0)
    stok = int(pg.eval_on_selector("#stok-produk", "e => e.options[e.selectedIndex].text").rsplit("stok ", 1)[1].rstrip(")"))
    pg.fill("#stok-jumlah", str(stok + 7))
    pg.click("#form-stok button[type=submit]")
    pg.wait_for_timeout(800)
    check("a stock count that goes up shows +7 in green", "+7" in pg.inner_text("#tabel-pergerakan") and color(pg, "#tabel-pergerakan .perubahan-positif") == GREEN, color(pg, "#tabel-pergerakan .perubahan-positif"))
    pg.select_option("#stok-produk", index=0)
    pg.fill("#stok-jumlah", "1")
    pg.click("#form-stok button[type=submit]")
    pg.wait_for_timeout(800)
    check("a stock count that goes down shows in red", color(pg, "#tabel-pergerakan .perubahan-negatif") == RED, color(pg, "#tabel-pergerakan .perubahan-negatif"))
    pg.reload(wait_until="networkidle")
    check("the stock movements survive a reload", pg.locator("#daftar-pergerakan tr").count() >= 2, pg.locator("#daftar-pergerakan tr").count())
    # promo: create, switch off, and the switch must survive a reload (the persistence defect of issue 8)
    pg.fill("#promo-nama", "Promo E2E")
    pg.select_option("#promo-produk", index=1)
    pg.fill("#promo-persen", "10")
    pg.click("#form-promo button[type=submit]")
    pg.wait_for_timeout(800)
    li = pg.locator("#daftar-promo li", has_text="Promo E2E")
    check("a promo is created and offers Nonaktifkan", li.count() == 1 and "Nonaktifkan" in li.inner_text())
    li.get_by_text("Nonaktifkan").click()
    pg.wait_for_timeout(800)
    pg.reload(wait_until="networkidle")
    check("the promo switch is still OFF after a reload (it was stored)", "Aktifkan" in pg.locator("#daftar-promo li", has_text="Promo E2E").inner_text() and "Nonaktifkan" not in pg.locator("#daftar-promo li", has_text="Promo E2E").inner_text())
    pg.screenshot(path=str(shots / "produk.png"), full_page=True)
    # cashier: open a shift, a sale with a note and an item discount, the cart subtotal
    pg.goto(base + "/kasir", wait_until="networkidle")
    pg.wait_for_selector(".kartu-produk")
    if pg.locator("#form-buka-shift").is_visible():
        pg.fill("#kas-awal", "50000")
        pg.click("#tombol-buka-shift")
        pg.wait_for_timeout(1200)
    check("the shift panel shows Kas Awal after Buka Shift", "Kas Awal" in pg.inner_text("#panel-shift"))
    kopi = pg.locator(".kartu-produk").filter(has_text="Kopi Susu").first
    kopi.click()
    kopi.click()
    pg.fill(".item-catatan", "e2e tanpa es")
    pg.fill(".diskon-item", "2000")
    pg.dispatch_event(".diskon-item", "input")
    pg.wait_for_timeout(300)
    check("the cart subtotal drops by the item discount (36.000 - 2.000 = 34.000)", "34.000" in pg.inner_text("#subtotal"), pg.inner_text("#subtotal"))
    pg.screenshot(path=str(shots / "kasir.png"), full_page=True)
    # a phone: no horizontal scroll on the cashier screen
    pg.set_viewport_size({"width": 390, "height": 844})
    pg.goto(base + "/kasir", wait_until="networkidle")
    check("phone width: no horizontal scroll on the cashier screen", pg.evaluate("document.documentElement.scrollWidth <= innerWidth"), pg.evaluate("[document.documentElement.scrollWidth, innerWidth]"))
    pg.screenshot(path=str(shots / "kasir_hp.png"), full_page=True)
    check("no JavaScript error on any page", not errs, errs[:2])


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--app", help="the pos-kafe checkout to start on a temp database")
    ap.add_argument("--base", help="the URL of an app that is already running")
    ap.add_argument("--app-python", default=sys.executable, help="the Python that has the app's dependencies (default: this one; Playwright may live in another virtual environment)")
    ap.add_argument("--user", default="admin")
    ap.add_argument("--password-env", default=None, help="the NAME of an environment variable that holds the password (default: the app's seed account)")
    ap.add_argument("--shots", default="shots")
    o = ap.parse_args()
    if bool(o.app) == bool(o.base):
        ap.error("give exactly one of --app and --base")
    shots = Path(o.shots)
    shots.mkdir(parents=True, exist_ok=True)
    password = os.environ.get(o.password_env) if o.password_env else "admin123"
    if not password:
        ap.error(f"the environment variable {o.password_env} is empty")
    proc = None
    base = o.base
    if o.app:
        proc, base = start_app(o.app, o.app_python)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(args=["--no-sandbox"])
            pg = b.new_context(viewport={"width": 1280, "height": 900}).new_page()
            scenarios(pg, base, o.user, password, shots)
            b.close()
    finally:
        if proc:
            proc.terminate()
            proc.wait(timeout=10)
    print(f"{sum(results)} of {len(results)} checks passed")
    return 0 if results and all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
