"""Browser check of the foreman's automatic reading (SPEC_FOREMAN_AUTO_READ), written by Claude outside Argus (2026-12-09).

It opens the running chat in Chromium (Playwright), serves the app.js and app.css of THIS checkout, and fakes only what the check needs: the foreman's session (its newest entry becomes a flagged
reading proposal) and /api/prepare and /api/confirm (so nothing starts and nothing is spent). It checks: the countdown with Batal and Mulai sekarang, the automatic prepare (with auto) and confirm after
the countdown, Batal falling back to the offer, an unflagged proposal never starting by itself, a typed \"ya\" starting the newest unused read proposal and NOT going to the foreman, a longer message going to
the foreman, and a used proposal showing no countdown.

    python auto_flow.py <the id of an OPEN foreman session of the running chat> [http://127.0.0.1:8711]
"""
import json, sys, urllib.request, time
from playwright.sync_api import sync_playwright
import os
W=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "router", "chat_static") + "/"
JS=open(W+"app.js").read(); CSS=open(W+"app.css").read()
SESSION=sys.argv[1] if len(sys.argv) > 1 else sys.exit("usage: python auto_flow.py <an OPEN foreman session id of the running chat> [base url]")
BASE=sys.argv[2] if len(sys.argv) > 2 else "http://127.0.0.1:8711"
live=json.load(urllib.request.urlopen(f"{BASE}/api/manager/{SESSION}"))
def fabricate(auto=True, used=False):
    d=json.loads(json.dumps(live))
    conv=d["conversation"]
    last=[e for e in conv if e.get("from")=="manager"][-1]
    # drop later entries so the proposal is the newest thing said
    idx=conv.index(last); d["conversation"]=conv[:idx+1]; last=d["conversation"][idx]
    last["propose"]={"route":"read","repo":"pos-kafe","text":"Fitur apa yang kurang?","why":"baca"}
    last["used"]=({"action":"project_research_new","job":"j20261209_999999_aaaa"} if used else None)
    last.pop("evidence",None)
    if auto: last["auto"]="explicit"
    else: last.pop("auto",None)
    d["next_steps"]=[]; d["topic_steps"]=[]
    return d
calls=[]
def run(label, auto, used=False, actions=None):
    calls.clear()
    data=fabricate(auto,used)
    def handle(route):
        req=route.request; u=req.url
        if u.endswith("/static/app.js"): return route.fulfill(status=200,content_type="application/javascript",body=JS)
        if u.endswith("/static/app.css"): return route.fulfill(status=200,content_type="text/css",body=CSS)
        if u.endswith(f"/api/manager/{SESSION}"): return route.fulfill(status=200,content_type="application/json",body=json.dumps(data))
        if u.endswith("/api/prepare"):
            body=json.loads(req.post_data or "{}"); calls.append(("prepare",body.get("action"),body.get("auto"),body.get("source_turn")))
            card={"action":"project_research_new","flags":[],"turn_cap_usd":0.3,"job_cap_usd":0.3,"counts":{"withheld_name":0,"withheld_content":0,"kept":30},
                  "source":{"from":"manager","job":SESSION,"turn":body.get("source_turn"),"edited":False,**({"auto":"explicit"} if body.get("auto") else {})},
                  **({"auto_ok":True} if body.get("auto") else {}),"title":"x","plain":"Read","facts":[]}
            return route.fulfill(status=200,content_type="application/json",body=json.dumps({"card":card,"token":"t1","min_delay_s":0.1,"expires_s":300,"exposure_usd":0.3}))
        if u.endswith("/api/confirm"):
            calls.append(("confirm",)); return route.fulfill(status=200,content_type="application/json",body=json.dumps({"job":"j20261209_999999_aaaa"}))
        if "/api/manager/turn" in u: calls.append(("TURN-SENT-TO-FOREMAN",req.post_data)); return route.fulfill(status=200,content_type="application/json",body="{}")
        return route.continue_()
    with sync_playwright() as p:
        b=p.chromium.launch(args=["--no-sandbox"]); pg=b.new_page(viewport={"width":390,"height":844})
        errs=[]; pg.on("pageerror",lambda e:errs.append(str(e)))
        pg.route("**/*",handle)
        pg.goto(BASE+"/",wait_until="networkidle"); pg.wait_for_timeout(1500)
        t=pg.inner_text("body")
        print(f"[{label}] countdown shown:", "dalam" in t and "Batal" in t, "| offer buttons (Mulai):", pg.locator("button", has_text="Mulai").count(), "| 'atau balas ya':", "atau balas ya" in t)
        if actions: actions(pg)
        pg.wait_for_timeout(1500)
        print(f"[{label}] calls:", calls, "| errors:", errs[:2])
        pg.screenshot(path=f"auto_{label}.png")
        b.close()
# 1. auto: wait for the countdown to run out
run("countdown_runs_out", True, actions=lambda pg: pg.wait_for_timeout(6500))
# 2. auto: Batal before zero -> nothing starts, the offer is shown
def cancel(pg):
    pg.locator("button", has_text="Batal").first.click(); pg.wait_for_timeout(6000)
    print("[batal] after Batal the offer is there:", pg.locator("button", has_text="Mulai").count()>0, "| countdown gone:", "dalam" not in pg.inner_text("body"))
run("batal", True, actions=cancel)
# 3. not auto: only the offer, nothing starts by itself
run("offer_only", False, actions=lambda pg: pg.wait_for_timeout(6500))
# 4. typed yes on the offer
def yes(pg):
    ta=pg.locator("#message"); ta.fill("ya"); pg.locator("#issue-form button[type=submit], #issue-form button").last.click(); pg.wait_for_timeout(1500)
run("typed_yes", False, actions=yes)
# 5. a longer message is an ordinary message
def longer(pg):
    ta=pg.locator("#message"); ta.fill("ya tapi cek shift saja"); pg.locator("#issue-form button[type=submit], #issue-form button").last.click(); pg.wait_for_timeout(1500)
run("ya_tapi", False, actions=longer)
# 6. an auto proposal already used shows no countdown
run("used", True, used=True, actions=lambda pg: pg.wait_for_timeout(5500))
