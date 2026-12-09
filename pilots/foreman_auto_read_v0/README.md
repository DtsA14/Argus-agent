# foreman_auto_read_v0: the browser check of the foreman's automatic reading (2026-12-09)

`auto_flow.py` (see its docstring) is the check Claude ran in a real Chromium against the running chat for SPEC_FOREMAN_AUTO_READ, with the foreman's session and the prepare/confirm API faked so that
nothing starts and nothing is spent. Playwright and its chromium are needed (here `~/pos_eval/.venv-pw`).

Result on 2026-12-09 (all six cases as expected): the countdown shows and runs out into one prepare (`auto: explicit`) and one confirm; a Batal before zero starts nothing and shows the offer; an unflagged
proposal never starts by itself; a typed "ya" prepares without `auto` and is not sent to the foreman; "ya tapi cek shift saja" is sent to the foreman as an ordinary message; a used proposal shows no countdown.

Not covered by this script: the real server side (covered by `tests/test_foreman_auto_read.py`), a real reading, a phone's tab suspension.
