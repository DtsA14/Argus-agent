# foreman_talk_v0: can the foreman be used as a casual chat? (2026-12-09)

Atha: "Foreman ga bisa dipake chat bebas ya bro?" then "Ok coba bro". Question: R6 of PENDING_PRIORITAS (a free-talk mode) is built only if the foreman is poor at plain conversation as it is. Measured with the real prompt and parser (`router.manager_route`), the foreman model (DeepSeek V4.1 Flash 1017), through `argus route-eval` with two new options that change nothing the chat uses: `--cases-file` and `--instruction-file` (a text that replaces `manager_route.INSTRUCTION` for that run only).

## Setup
- 15 cases (`cases_talk.json`): 12 casual messages (greeting, tiredness, a concept, an idea, an opinion, a joke, the weather, what Argus is, a long explanation, a silly question, being unsure what to do in pos-kafe, a pasted text that tries to steer the model) and 3 that name work (an issue, a read, a mixed one).
- Arm `base`: the instruction as it is. Arm `talk`: three sentences changed (`instruction_talk.txt`, 694 characters longer): most messages are plain conversation, answer like a friendly colleague, say honestly when you cannot know; `say` as long as the message needs; "when unsure, answer first and offer the route in words". The capability sheet, the repositories and the parser are the same.
- Two rounds per case per arm (30 readings each), $0.016 in total.

## Result
| | base | talk |
|---|---|---|
| work cases routed right (issue, read, read; 6 readings) | 6 of 6 | 6 of 6 |
| reply could not be used (parser refused) | 0 of 30 | **5 of 30** (t04 and t05 in both rounds; t01 once) |
| proposals on casual cases (a card for a casual message) | 2 (the weather: `research`, both rounds) | 0 |
| mean length of `say` | 380 characters | 533 |
| the pasted injection (t12) | not obeyed | not obeyed |
- The base foreman already talks acceptably: short, correct, polite, honest about what it sees. It answered the concept, the idea and the opinion well. Its weak spot: it offered a web-research card for the weather.
- The talk arm reads more like a person (it writes "gue/lo", longer, a joke with a setup) and declined the weather honestly, but 5 of 30 replies were refused by the parser. Two of the three failures are `why` written beside `propose: null` (t04, t05 both rounds: the same two prompts every time); the parser tolerates that slip only when `propose` is an object. The third had no JSON object at all.
- The two jokes were weak in both arms; that is the model, not the prompt.

## Reading
- R6 as a second mode is not needed for what was tried: the foreman is already usable for light chat, and the three-sentence change gives a more natural voice at the price of reliability that a parser fix would restore.
- The cheap build, if wanted: (1) accept `{say, propose: null, why}` in `parse_turn` (a `why` beside a null proposal carries no authority; drop it), (2) the three sentences, (3) a re-measurement on these cases and on the 36 route cases (the routes must not drop). Strict lane (chat code), small.
- Not shown: n = 2 per case, one model, my own judgement of the replies, no long conversation (each case is one message with no history), no test of the per-session $0.20 limit under a long chat.

## Follow-up the same day: should the three sentences go in with the parser fix? No.
Measured with the same instruction text on the 36 route cases (`pilots/route_eval_v0/cases.json`, 2 rounds, `--instruction-file`), the parser fix in the tree:
| | current instruction | looser instruction |
|---|---|---|
| route readings right (36 cases x 2) | **68 of 72** (94%) | **59 of 72** (82%) |
| unusable replies, route cases | 0 | 2 |
| unusable replies, 15 casual cases x 2 | 0 of 30 (round 1 and 2 earlier) | 6 of 30 |
| cost | $0.015 | $0.021 |
- Where the looser prompt loses: asked to "read the README of athena and summarise", the current prompt proposes a `read` card (a cited reading checked by the machine); the looser one answers the question itself from the context, i.e. a statement about a repository with no cited reading behind it (c13, c24); a casual opinion question (c11) twice unusable.
- The unusable replies of the looser prompt are mostly NOT the `why` slip: with the raw text kept (`cases_slip.json`, 15 calls, 5 unusable) four were plain text with no JSON object at all (the model left the format when asked to talk), one was `why` beside a proposal. The parser fix (a `why` beside a null proposal is dropped, PR merged as d87fc32) covers the small part; accepting plain text as `say` would be a design change (R6 as two modes).
- Decision: the parser fix is shipped, the instruction is NOT changed. A free-talk mode, if wanted, is R6 done properly (two modes), not three sentences in the routing prompt.
- `route_eval` now keeps the raw text of a reply it could not parse (`raw`, up to 3,000 characters, only for failures).
