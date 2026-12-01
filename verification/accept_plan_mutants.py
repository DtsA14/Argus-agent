import subprocess, sys, time, os
WT = "/home/ubuntu/wt-accept-mut"
PY = "/home/ubuntu/pilot3a_live/.venv-verify/bin/python"
T_ACC = ["tests/test_chat_accept.py"]
T_CLI = ["tests/test_accept_plan_cli.py"]
T_PLAN = ["tests/test_chat_plan.py"]
M = [  # (name, file, old, new, tests)
 ("then_step always", "scripts/argus.py", "            if o.then_step:                                     # the apply stands", "            if True:                                     # the apply stands", T_CLI),
 ("drop key_file refusal", "scripts/argus.py", 'if o.cmd == "apply" and o.then_step and (o.via != "ui" or not o.yes or not o.key_file):', 'if o.cmd == "apply" and o.then_step and (o.via != "ui" or not o.yes):', T_CLI),
 ("auto_next truthy", "router/queue.py", 'ap.get("auto_next") is not True', 'not ap.get("auto_next")', T_CLI),
 ("window doubled", "router/queue.py", "> AUTO_WINDOW:", "> AUTO_WINDOW * 2:", T_CLI),
 ("window off by one", "router/queue.py", "> AUTO_WINDOW:", ">= AUTO_WINDOW + 1000:", T_CLI),
 ("go auto_next without ui", "router/queue.py", 'if auto_next and via != "ui":', 'if False:', T_CLI),
 ("next +2", "router/queue.py", 'n = mine[0]["n"] + 1', 'n = mine[0]["n"] + 2', T_CLI),
 ("step item None", "router/queue.py", "item_n=n, auto=True)", "item_n=None, auto=True)", T_CLI),
 ("keep auto mark", "router/queue.py", '        item.pop("auto", None)\n', '', T_CLI),
 ("card item ignored", "router/queue.py", "if item is not None and item != n:", "if False:", T_CLI),
 ("step auto without via", "router/queue.py", 'if auto and (via != "ui" or item_n is None):', 'if False:', T_CLI),
 ("no same check", "router/chat_accept.py", "if not same:", "if False:", T_ACC),
 ("no environment check", "router/chat_accept.py", ' and q.get("environment") == environment', '', T_ACC),
 ("audit fail ignored", "router/chat_accept.py", "            except OSError:\n                return self._stop(out, \"go\", \"the audit could not be written: nothing was released\")", "            except OSError:\n                pass", T_ACC),
 ("go exception escapes", "router/chat_accept.py", "        except Exception as e:                                           # nothing raises after command 1", "        except KeyError as e:                                           # nothing raises after command 1", T_ACC),
 ("step exception escapes", "router/chat_accept.py", "        except Exception as e:\n            return self._stop(out, \"step\"", "        except KeyError as e:\n            return self._stop(out, \"step\"", T_ACC),
 ("drafter cap unchecked", "router/chat_accept.py", ' or rq_nano(step_card["drafter_cap_usd"]) != rq_nano(card["drafter_cap_usd"])', '', T_ACC),
 ("list sha unchecked", "router/chat_accept.py", 'if go_rp["sha"] != rq.list_sha(q):', 'if False:', T_ACC),
 ("auto_next always on", "router/chat_accept.py", 'go_rp["auto_next"] = bool(rp.get("auto_next"))', 'go_rp["auto_next"] = True', T_ACC),
 ("card auto_next fixed", "router/chat_accept.py", '"auto_next": auto == "1", "queue"', '"auto_next": True, "queue"', T_ACC),
 ("rp auto_next fixed", "router/chat_accept.py", '"reason": reason if need_reason else None, "auto_next": auto == "1"}', '"reason": reason if need_reason else None, "auto_next": True}', T_ACC),
 ("never need reason", "router/chat_accept.py", "ratio is None or ratio >= plans_ratio(), ratio_text", "False, ratio_text", T_ACC),
 ("timeout as not released", "router/chat_accept.py", 'if a.last_exit == "timeout":                                 # `queue go` was cut', 'if False:                                 # `queue go` was cut', T_ACC),
 ("stage GO reruns approve", "router/chat_accept.py", 'STAGE_GO = ("go", "step")', 'STAGE_GO = ("plan", "go", "step")', T_ACC),
 ("then_step not in card", "router/chat_apply.py", '        out["then_step"] = then ', '        pass ', T_ACC),
 ("then_step flag always", "router/chat_apply.py", 'if rp.get("then_step"):', 'if True:', T_ACC),
 ("exposure 0", "router/chat_actions.py", 'if card["action"] in ("queue_go", "plan_accept"):', 'if card["action"] in ("queue_go",):', T_ACC),
 ("net ignores plan_accept", "router/chat_plan.py", 'or (r.get("action") == "plan_accept" and r.get("attempt") == "go"))', 'or False)', T_ACC),
 ("param auto_next removed", "router/chat.py", '"ack", "auto_next", "queue"', '"ack", "queue"', T_ACC),
 ("plan_accept not in ACTIONS", "router/chat_actions.py", '"queue_go", "plan_accept", "queue_step"', '"queue_go", "queue_step"', T_ACC),
 ("human inputs unchecked", "router/chat_plan.py", 'if ack != ",".join(map(str, need_ack)):', 'if False:', T_PLAN + T_ACC),
]
only = sys.argv[1:] 
res = []
for i, (name, f, old, new, tests) in enumerate(M):
    if only and str(i) not in only: continue
    path = os.path.join(WT, f)
    src = open(path).read()
    if src.count(old) != 1:
        print(f"{i} {name}: PATTERN COUNT {src.count(old)}", flush=True); res.append((name, "BADPATTERN")); continue
    open(path, "w").write(src.replace(old, new))
    t0 = time.time()
    try:
        r = subprocess.run(["bash", "-c", f"ulimit -v 6000000; cd {WT} && timeout 400 {PY} -m pytest {' '.join(tests)} -q -x -p no:cacheprovider 2>&1 | tail -3"], capture_output=True, text=True, timeout=450)
        out = r.stdout
        verdict = "SURVIVED" if " passed" in out and " failed" not in out and "error" not in out.lower() else "killed"
    except subprocess.TimeoutExpired:
        verdict = "killed(timeout)"
    finally:
        open(path, "w").write(src)
    print(f"{i} {name}: {verdict} ({time.time()-t0:.0f}s)", flush=True)
    res.append((name, verdict))
print("RESULT", sum(1 for _, v in res if v.startswith("killed")), "killed of", len(res), "; survived:", [n for n, v in res if v == "SURVIVED"], "; bad:", [n for n, v in res if v == "BADPATTERN"])
