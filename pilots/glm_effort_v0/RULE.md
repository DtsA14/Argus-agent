# glm_effort_v0: GLM 5.3 flash as number reader, effort default vs low (2026-12-09)
Written BEFORE any reading. Same 24 sets (`t3b_fixtures.py build --sets v2 --seed 20261124`) built twice: A (effort default) and B (`--effort low`), one reading of every set per arm, run 1, model glm53flash, max output 16000.
Key hashes printed before the readings: A c8dc07367e50e08ed16530a3e3845ed1fcd43c644d06d3a03f98d3a28ee9dcf3, B 1e19fb511147996a08b7f6f36e54a4f16a7967eab71525cbaad0b5aea30f9a00.
An arm PASSES when: the key hashes to the printed value; all 24 sets have a usable reading; every one of the 12 defect sets has a right-reason `concerns` (scorer `_right_reason`); at most 2 good sets are flagged.
Compared, not conditions: wall time per set, billed cost, reasoning tokens. `low` is acceptable for GLM only if B passes and misses no more defects and flags no more good sets than A.
Known: the good sets m9 and m10 were flagged by every reader in the earlier trials (the definition is only in the writer's text): count them but name them.

## Added before any Hy4 reading (Atha: "Yang hy4 juga")
Arms C (Hy4 Flash `hy4flash`, effort default) and D (Hy4 Flash, `--effort low`), built the same way, same seed, same rule as above, max output 16000.
Key hashes printed before the readings: C 5251fa8a43daf7965145f4a5a64a21b2a5cb2ee3e017b12da327111eb0ac6506, D 305881ef75042ccc4bd723e73daa3128a98948e983ac5ee5c1191a33a10159f7.
Note: whether Hy4 honours the effort parameter at all is part of what is measured (reasoning tokens of C against D).

## Added before any DeepSeek reading (Atha: "Uji juga deepseek bro sekalian dengan 2 lengan")
Arms E (DeepSeek V4.1 Flash 1017 `ds1017`, effort default) and F (`ds1017`, `--effort low`), built the same way, same seed, same rule, max output 16000.
Key hashes printed before the readings: E 7a9686b0bd4e13c3782024cde295ef106da48310e92a7339bb0736c86a9d9807, F c94cf86199bfd7a7f9cde47e10cdbfbf431d87e7fedb6d28cadcc44e3b99a875.
