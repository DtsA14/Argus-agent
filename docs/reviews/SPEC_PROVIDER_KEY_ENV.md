# SPEC_PROVIDER_KEY_ENV, Rev 0 (2026-12-10) - one provider's key file from the environment

Light lane with the config change (Atha, 2026-12-10: "Ok langsung pasang hydrogen medium").

**Problem.** The chat gives every stage it starts ONE `--key-file PATH` (the code key). With the drafter on Gemini, a drafting stage needs a Gemini key and the chat's file holds another provider's key: `live()` refuses it ("does not look like one gemini key"; nothing is sent to Google). A stage of two providers (Gemini drafter and an OpenRouter coder) is refused too ("holds one key; this stage needs 2").

**Change.** `router/job.py provider_key_files(files, keys, environ)`, applied in `live()` after the arguments are read: when the files given are the single path, each provider the stage needs that has `ARGUS_KEY_FILE_<PROVIDER>` (capitals) in the environment takes that file; the single path then serves the one provider left, if exactly one is. More than one left, no variable, or a variable for a provider the stage does not need: as given, and the later refusals stand. The named form (`PROVIDER=PATH`) is exact and never changed. The environment file goes through the same `read_key_file` checks (regular file, mine, 0600, outside repositories and jobs/), the same prefix and swapped-key checks.

**Deploy.** A drop-in of the user unit `argus-chat` sets the variable for the chat; the spawned stage processes inherit it. The chat restarts after a check that nothing runs.

**Config in the same PR:** `roles.drafter` -> `gemini:gemini-4-hydrogen`, `params: {thinking_level: medium}`, `drafter.attempt_usd` 0.35 -> 0.55, `max_output_tokens_by_model` gains the model. Pilot: pilots/gemini_drafter_v0. Rollback in the config comments.

**Tests:** the resolution table; through `live()`: Gemini stage with the chat's file uses the environment file; without the variable the chat's key never goes to Gemini; two providers; the file checks apply; a stage without Gemini ignores the variable. 9 mutants.
