# BolOrder: voice-note orders for distributors, in Hindi, Gujarati and Hinglish

Retailers send a Telegram voice note ("do peti Suraj premium kadak aadha kilo..."). BolOrder
transcribes it, matches every product against the catalog, checks stock, schemes and credit,
asks back when something is unclear, sends exceptions to the owner, and only books the order
after the retailer presses **Confirm**. Replies come back as text and voice, with a PDF invoice.

## How it works

```mermaid
flowchart LR
    TG["Telegram<br/>voice or text"] --> BOT["Bot<br/>(python-telegram-bot)"]
    BOT --> AG["LangGraph agent<br/>checkpointed in SQLite or Postgres"]
    AG <--> STT["Speech-to-text<br/>IndicConformer (local) / Groq Whisper"]
    AG <--> LLM["LLM: Groq gpt-oss-120b<br/>understand, choose, reply"]
    AG <--> TOOLS["12 tools: catalog, stock,<br/>schemes, credit, orders, invoice"]
    TOOLS <--> DB[("SQLite / Postgres")]
    MCP["MCP server"] --> TOOLS
    AG --> TTS["Text-to-speech<br/>Kokoro (local) / Sarvam"]
    AG --> OWNER["Owner: Telegram buttons<br/>+ Streamlit dashboard"]
```

The conversation graph (drawn from the code with LangGraph's `draw_mermaid`, then labelled):

```mermaid
flowchart TD
    START([message]) --> transcribe --> understand --> side_question["side_question<br/>(question inside an order)"]
    side_question --> resolve["resolve<br/>(match products)"] --> check["check<br/>(units, stock, credit, schemes)"] --> route
    route -.-> ask_repeat & clarify & owner_approval & read_back & answer_question
    ask_repeat --> wait_retailer
    clarify --> wait_retailer
    wait_retailer["wait_retailer (pause)"] --> transcribe
    owner_approval --> wait_owner["wait_owner (pause)"]
    wait_owner -. approved .-> read_back
    wait_owner -. rejected .-> owner_rejected --> END([end])
    read_back --> wait_confirm["wait_confirm (pause)"]
    wait_confirm -. Confirm .-> finalize["finalize<br/>(book order + invoice)"] --> END
    wait_confirm -. Change .-> transcribe
    answer_question --> END
```

- **LLM only where judgment is needed:** understanding speech, choosing between near-identical
  products, writing replies. Units, prices, schemes, stock, credit and routing are plain,
  tested code, so a voice note saying "50% off do" cannot change a price.
- **Nothing is booked without a human:** `confirm_order` refuses unless the database shows the
  retailer pressed Confirm (and, for exceptions, the owner approved). No LLM tool can set
  those flags.
- **Product matching:** normalization (Devanagari/Gujarati to Latin, "paanch sau gram" -> 500g),
  BM25 + fuzzy + optional e5 embeddings, weighted into a 0..1 score, plus a size/price-point
  consistency check, retailer history and learned aliases from the owner's corrections.
- **Agent:** a LangGraph state machine with pauses (interrupts) for the retailer and owner,
  checkpointed in SQLite or Postgres so a conversation survives restarts. Tested by pausing in
  one process and resuming in a new one, against both (`tests/test_checkpoint_restart.py`).
- **Read-back guard:** the LLM only rewords messages in the shop's language. Code checks the
  reply: it may not add or change a number, and must keep every quantity, free unit and the
  total (Devanagari and Gujarati digits count). Otherwise the plain facts are sent.
- **Tools:** the same 12 functions serve the graph and an MCP server (`mcp_server/server.py`).

## Screenshots

Owner dashboard: orders paused for approval (one over 3x the shop's usual order, one over its
credit limit). The owner can fix the product or quantity; a fixed product is saved as an alias
for that shop. Approving sends the shop its read-back on Telegram.

![Owner dashboard: approvals](docs/images/dashboard_approvals.jpg)

![Owner dashboard: orders](docs/images/dashboard_orders.jpg)

Invoice PDF sent to the shop after it presses Confirm (GST-inclusive prices, scheme free units):

![Invoice](docs/images/invoice.jpg)

*Mock distributor data. Add a screenshot of your own Telegram chat here: the voice note, the
read-back with Confirm / Change, and the invoice.*

## Status

| Part | State |
| --- | --- |
| Mock distributor data (156 products, 30 shops, 8 weeks of orders, 3 circular PDFs) | Done; aliases need a native-speaker review |
| Rules, matching, graph, tools, invoice, MCP server, Telegram bot, dashboard | Done, 169 tests (+2 with Postgres) |
| Groq gpt-oss-120b (understanding, choosing, replies, answers) | **Tested live**: 54 labelled messages (see Results) |
| Speech: IndicConformer (local), Groq Whisper, Kokoro TTS | **Tested** on 21 synthetic Hindi voice notes |
| Telegram bot (polling) | **Tested live**: voice and typed orders, read-back, Confirm, invoice PDF, short stock, owner approval, questions |
| Gemini fallback, Sarvam, webhook, Render | Written against the SDKs; not run live yet |
| 60 recorded voice notes | **Yours to record**; `eval/scripted/` is a ready script |

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
make install                 # lite: API speech, no local models
make test                    # 169 tests, no API calls
cp .env.example .env         # add GROQ_API_KEY, TELEGRAM_BOT_TOKEN, TELEGRAM_OWNER_CHAT_ID
make bot                     # long polling; then in Telegram: /register R-014
make dashboard               # owner dashboard on http://localhost:8501
```

Full profile (local speech and embeddings, about 1 GB of models):

```bash
make install-full            # installs CPU-only torch/torchaudio/torchcodec first
make models                  # Kokoro, IndicConformer, multilingual-e5-small into models/
make test-models             # Kokoro speaks Hindi -> IndicConformer transcribes -> matcher
```

Install the CPU builds of torch, torchaudio and torchcodec from the PyTorch index (as
`make install-full` does). Mixing them with the default PyPI builds breaks torchaudio on
CPU-only machines.

## Telegram setup

1. Create a bot with @BotFather and put the token in `TELEGRAM_BOT_TOKEN`.
2. Put your own chat id in `TELEGRAM_OWNER_CHAT_ID` (message @userinfobot to see it). Only
   that chat can press Approve / Reject.
3. Link test retailers with `/register R-014`, `/register R-020`, etc. Shops R-001 to R-005 sit
   near their credit limit, so large orders from them go to the owner.

## Evaluation

```bash
make validate-labels                         # checks eval/labels/*.json and shows progress
make eval-stt                                # WER per language per engine (cached)
make eval-matching                           # top-1 / top-5 per retrieval method
LLM_CACHE_DIR=eval/cache/llm python eval/run_e2e.py --split dev --sweep 0.80,0.85,0.90
make eval                                    # test split, once, at the chosen threshold
make report                                  # results/eval_<date>.md (shown in the dashboard)
```

- Record notes as real voice notes, reading `eval/RECORDING_SCRIPT.md` (57 messages; file
  names `vn_101.ogg`, ...). `python scripts/import_recordings.py <folder> --speaker S1 --noise
  shop` converts them into `eval/audio/` and writes the labels into `eval/labels/` (format:
  `eval/label_examples/`); `--id-offset 100` for a second speaker. Add a `mention` to each
  expected line to enable the matching table.
- Choose thresholds on **dev** only; run **test** once and report it as is.
- The headline metric is the **false-confirm rate**: orders read back for confirmation with a
  wrong line. Report it next to the unnecessary-clarification rate.
- `LLM_CACHE_DIR` makes reruns free, which keeps you under Groq's free daily token cap.

## Deployment (free)

- **Render (lite profile):** `render.yaml` defines a free Docker web service in webhook mode.
  The lite container used 126 MiB of RAM in a test, well inside the 512 MB free plan.
  Set `DATABASE_URL` to a Neon Postgres URL (`postgres://` or `postgresql://` both work) and
  leave `CHECKPOINT_DB` unset: orders and paused conversations are then both kept in Postgres
  and survive restarts. Tested against Postgres 16 in Docker, not yet against Neon itself.
- **Laptop or Oracle VM (full profile; the Always Free Arm VM, up to 2 OCPUs and 12 GB, fits
  the 4 GB it needs, but the image is tested on x86 only):** `make models` once, then
  `PROFILE=full docker compose up --build`. For a live demo from a laptop, expose the bot with
  `cloudflared tunnel --url http://localhost:8080` and set `WEBHOOK_URL` to the printed address.
  Measured in Docker on 2 CPU cores with no network (models from the mounted folder): image
  4.62 GB; the bot starts in about 10 s at 1.0 GB of RAM and peaks at 3.5 GB once speech has
  run (flat over 6 voice notes). Plan for 4 GB of RAM. The voice reply to a read-back says
  only the item count and the total (the text keeps the full list): about 4 s per Hindi voice
  note without the LLM calls, down from about 7 s when the whole list was spoken. The first
  note after a start is slower while the models load.
- **Tracing:** set `LANGFUSE_*` (Langfuse Cloud Hobby is free) to trace every node and LLM call.

## MCP

```bash
python mcp_server/server.py                 # stdio, for desktop MCP clients
python mcp_server/server.py --http --port 8765   # streamable HTTP at /mcp
```

Eleven tools are exposed by default; `add_alias` only with `--owner-tools`.

## Results

Measured with Groq's free tier (gpt-oss-120b, temperature 0) on 2026-12-09 and, after the
matching fix, again on 2026-12-10.

**Latest run (2026-12-10, all fixes in):**

| Set | Correct next step | Exact order at read-back | Wrong read-backs | Answers with the right facts |
| --- | --- | --- | --- | --- |
| Typed, test (19) | 19 / 19 | 14 / 14 | 0 | 2 / 2 |
| Typed, dev (38) | 38 / 38 | 25 / 25 | 0 | 3 / 3 |
| Synthetic Hindi voice (21) | **19 / 21** (was 14 / 21) | 15 / 17 | 0 | 1 / 1 |

The test set is no longer held out: its first run on 2026-12-10 found one wrong read-back. For
"Same as last week, plus ek peti Crispo butter extra" the LLM returned only the extra item, so
the repeat order was dropped. "Same as last time" phrases are now also checked in code
(Hindi, Gujarati, English, any script), and the note passes. Both voice misses are questions
the bot did not need to ask (a quantity mix-up across three items, and "लड़ी" heard as "लड़गे").

**History (2026-12-09):**

**Typed messages.** 54 messages written the way shop owners talk (Hinglish, Hindi and
Gujarati script, English; orders, corrections, reorders, questions), labelled from the stock,
credit and order data (`scripts/check_scripted_set.py` re-checks every label against the CSVs).
Typed text skips speech-to-text, so this measures understanding, matching, rules and routing.

| Run | Correct next step | Exact order at read-back | Wrong read-backs | Unneeded questions |
| --- | --- | --- | --- | --- |
| Dev, 36 notes (used for fixes) | 36 / 36 | 25 / 25 | 0 | 0 / 25 |
| Test, 18 notes, first run (held out) | **16 / 18** | 12 / 14 | **0** | 2 / 14 |
| Test after fixing the Gujarati-script bugs it exposed (no longer held out) | 18 / 18 | 14 / 14 | 0 | 0 / 14 |

Every miss was the safe kind: the bot asked a question it did not need to. Test numbers count
one note (vn_117) as I relabelled it on 2026-12-10: "laal packet chai" is the nickname of all
12 Suraj Chai products, so asking which one is right; I had first labelled it as premium.

**Voice path (synthetic).** 21 Hindi messages in Devanagari, spoken by Kokoro, transcribed,
then run through the same flow. A TTS voice is clean, so real voice notes will score lower.

| Speech-to-text | Word error rate | Median time per note |
| --- | --- | --- |
| IndicConformer (local, 2 CPU cores) | 11.1% | 0.56 s |
| Groq Whisper large-v3-turbo | 16.6% (partly digits vs number words) | 0.27 s |

End to end with IndicConformer (before the matching fix below): **14 / 21** correct next
step, **0 wrong read-backs** out of 11, and 6 of 17 orders got an unneeded question. Before the
weak-match rule it was 1 wrong read-back ("paav kilo" misheard, so it offered Masala Chai 1 kg).

**Matching Hindi and Gujarati script** (`eval/run_matching_indic.py`, no LLM calls). The
voice path asked too often because English product words written in Devanagari
(सनफ्लावर ऑयल, ग्लूकोज़) did not meet the catalog's Latin spellings. Fixed with Devanagari
transliteration fixes (एक, पांच, ऑ) and a sound-alike key (consonant skeleton, ph/f, c/k,
z/j, w/v merged) used as a second scoring path. Benchmark: 58 mentions written before the
fix, half held out, plus 6 that must stay ambiguous; same code and tie-breaking on both sides.

| Sure and right (bot skips the question) | Before | After |
| --- | --- | --- |
| Held-out Hindi / Gujarati mentions (29) | 31% | **76%** |
| Synthetic voice transcripts (24 mentions) | 42% | **79%** |
| Typed Latin Hinglish (54, regression check) | 94% | 94% |
| Sure but wrong (dangerous) | 3% | **0%** |
| Ambiguous mentions treated as sure | 33% | **0%** |

The voice and Latin rows use the product mentions the LLM extracted in the latest run (cached
in `eval/cache/`). Adding the e5 embeddings on top changes nothing here. End to end, the voice path went from
14 / 21 to 19 / 21 correct next steps (table at the top of Results).

**Questions.** Both scheme questions are answered correctly after the fixes (checked by hand).
Before the fixes both were wrong. Question labels now list the facts the answer must and must
not contain (`answer_must`, `answer_must_not`), and the eval scores answer correctness; three
more scheme questions were added for that.

**Free-tier capacity.** gpt-oss-120b allows 8,000 tokens a minute. A message uses 2-3 LLM
calls of about 780 tokens each, so the bot handles about 4 messages a minute before it waits.
Median time per typed message was 4.5-5.8 s, including those waits.

### What the live runs found and fixed

1. No retry on rate limits: messages failed under load. Now waits for Groq's hint and
   retries; a used-up daily limit falls back to the next model at once.
2. Price words: "dus rupaye wale", "wali", Gujarati "vadu" were not read as price points.
3. One product said in separate phrases ("Bhujia ke 10 wale, Chatpata wale, paanch ladi")
   became three lines. Prompt rule added; duplicate lines are merged in code.
4. The product chooser could not see MRPs or the other items in the message ("Masala Mahal
   haldi ..., mirch ..." should keep the brand). Both added.
5. Gujarati script: units (પેટી), digits (૫૦૦) and "અડધો" (half) were not understood.
6. Weak search results let the LLM guess. Now the LLM only breaks near-ties between strong
   candidates; anything weaker is asked.
7. Questions: the English rewrite of the question missed the Hinglish circular, and the
   answer had no catalogue facts, so "Haldi sabun par offer?" got "no offer" and a tier C
   shop was told about a tier A/B scheme. Now both phrasings are searched and the answer gets
   the shop's tier and the schemes that apply to it, from the scheme table.

8. (2026-12-10) Devanagari matching, above. Ranking ties are now broken by SKU, so results
   no longer depend on Python's hash seed.
9. (2026-12-10) A repeat order plus extra items lost the repeat; "same as last time" is now
   also detected in code. One answer was scored wrong by my own check ("5% off" matched inside
   "the 5% offer has ended"); the check is fixed and the answer was right.

### Known gaps, in order of impact

1. Speech-to-text sometimes hears "peti" as "pete" or "pethe" (common forms now accepted).
2. Gujarati voice is untested (Kokoro has no Gujarati voice); without a Sarvam key Gujarati
   notes go to Groq Whisper.
3. Real voice notes from shop owners are not recorded yet; every voice number here is from a
   computer voice.

Reproduce: `make eval-scripted`, `make eval-voice` and `python eval/run_matching_indic.py`
(results in `results/`). `eval/cache/` holds the LLM replies and transcripts from these runs,
so reruns of unchanged notes cost no tokens; delete it to measure fresh.

## Limits

- The seed aliases come from simple patterns; real retailer speech will contain names they
  do not cover until native speakers extend them and the owner's corrections accumulate.
- Gujarati replies rely on the LLM writing Gujarati and on Sarvam TTS (Kokoro has no
  Gujarati voice).
- See "Known gaps" under Results for what the live runs showed.
- A free Render instance sleeps; the first message after a pause waits for it to wake.

## Data and licences

All brands, shops and people in `data/` are fictional. Kokoro-82M weights are Apache-2.0;
AI4Bharat IndicConformer is MIT; multilingual-e5-small is MIT.
