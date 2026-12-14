# BolOrder handoff: what is done, what is tested, what is left for you

## Tested in the build environment (Linux, Python 3.13, 2 CPU cores, no GPU)

- 169 automated tests pass (`make test`), with no API calls; 2 more run when
  `TEST_POSTGRES_URL` is set (168 passed against Postgres 16), 2 need the local models:
  - rules: units, tier pricing, schemes (buy-x-get-y, % off, tiers, dates), credit, routing
  - database: loading, orders, stock reservation, telegram linking, learned aliases
  - matching: normalization (Devanagari, Gujarati, number words, sizes), clear vs ambiguous
    mentions, learned aliases per shop, embedding plug-in, document search over the PDFs
  - LLM client: JSON parsing, repair retry, fallback to the next model, failure handling
  - 12 end-to-end conversations through the real LangGraph flow: clear order -> read-back ->
    Confirm -> invoice PDF; ambiguity -> clarification; change at read-back; over-credit ->
    owner approves / rejects / edits (and teaches an alias); question answered from a
    circular; reorder; greeting; reply-writer outage; Confirm-guard refusals
  - read-back number guard and exact money formatting; pause -> restart -> resume for the
    clarify and owner-approval pauses on SQLite (and Postgres with `TEST_POSTGRES_URL`)
  - evaluation metrics and `run_e2e` on the two example labels; MCP server tool listing and
    a real tool call; Telegram client requests; bot handler wiring
- Real local models (`make test-models`): Kokoro spoke a Hindi order, IndicConformer
  transcribed it word for word (WER 0.00, 4.0 s), the matcher picked TEA-PRM-500 (score 1.00,
  margin 0.24); multilingual-e5-small ranks the right product.

## Tested live with your Groq key (2026-12-09)

- 54 labelled typed messages (`eval/scripted/`) through the full flow on gpt-oss-120b:
  dev 36/36, test 15/18 on the first held-out run (17/18 after fixing the Gujarati-script bugs
  it exposed), 0 wrong read-backs anywhere. Details and the 7 fixes: README "Results".
- 21 synthetic Hindi voice notes: Kokoro -> IndicConformer (WER 10.7%) or Groq Whisper
  (WER 18.9%) -> full flow: 13/21 correct, 0 wrong read-backs, many unneeded questions
  (Devanagari matching gap, README "Known gaps").
- Both scheme questions answered correctly after the fixes (checked by hand).
- Revoke that key in the Groq console now: it was pasted into a chat. Create a new one for
  your `.env`.

## Tested live on Telegram (2026-12-10, polling, full profile, shop R-024)

- `/start` and `/register R-024` linked the chat to the shop.
- Two Hindi voice notes (Kokoro voice, forwarded into the chat): downloaded from Telegram,
  transcribed word for word by IndicConformer, matched to the right products, read back with
  Confirm / Change, confirmed -> order O-49CAD916, Rs 5,843.20, invoice PDF sent.
- Typed order for 10 tins of 15 L groundnut oil with only 8 in stock: the bot asked, gave the
  restock date, took "Ha", read back 8 tins, confirmed -> O-8A1ADBDF, Rs 20,416, invoice.
- Typed question "Marie pe koi scheme hai?": answered.
- Big order "25 pati Suraj premium ek kilo wala" (typo): the bot asked for the unit, took
  "25 peti", sent the owner an Approve / Reject message (Rs 71,280, over 3x the shop's
  average), the owner approved, the shop confirmed -> O-C9570DEE, invoice.
- Found and fixed: a question inside an order message was dropped (now answered first, then
  the order carries on); "pati" and misheard forms of "peti" were not units; network blips
  while polling printed long tracebacks (now one warning line; the library already retried).
  The bot now logs each message it sends.

## Changes on 2026-12-10 (no LLM calls needed)

- Hindi/Gujarati-script matching: Devanagari transliteration fixes (एक, पांच, ऑ) and a
  sound-alike key as a second scoring path. Held-out benchmark (`eval/matching_indic.json`,
  written before the fix): sure-and-right 31% -> 76%, voice transcripts 42% -> 79%, sure-but-
  wrong 3% -> 0%, Latin Hinglish unchanged at 94%. Before/after files: `results/matching_indic*.json`. `python eval/run_matching_indic.py`.
- Ranking ties are broken by SKU; results used to change with Python's hash seed.
- vn_117 was mislabelled ("laal packet chai" is every Suraj Chai product); relabelled, saved
  runs re-scored: first held-out test run 16/18 (was 15/18), after fixes 18/18.
- Question labels can list `answer_must` / `answer_must_not` facts; the eval scores answer
  content. 3 scheme questions added (57 labels).
- Dashboard bug found from a screenshot: the unit box always started at "case", so approving
  a "10 dabba" order unchanged would book 10 cases. Now starts at the unit the shop said
  (test added); the orders table shows shop names. A test isolation bug (Streamlit cache
  shared between tests) fixed too.
- README: architecture and conversation diagrams (the graph is drawn from the code), dashboard
  and invoice screenshots in `docs/images/`.
- Re-measured with a new Groq key (gpt-oss-120b, no fallbacks): typed test 19/19, dev 38/38,
  synthetic voice 19/21 (was 14/21), 0 wrong read-backs, 6/6 answers with the right facts.
  The first test run found a reorder-plus-extra note that dropped the repeat order; fixed with
  a code check for "same as last time" phrases (test added). Results: `results/*2026-12-10*`.
- Revoke the Groq key used for this run (pasted into the chat).

## Read-back guard and Postgres checkpoints (2026-12-10, later)

- **Number guard on LLM replies** (`numbers_kept` in `bolorder/graph.py`): the reply writer may
  reword, but may not add or change a number, and must keep each quantity, free unit and the
  total (Devanagari, Gujarati digits and commas are read). Otherwise the plain facts are sent
  and a warning is logged. 11 tests (`tests/test_reply_numbers.py`).
- Replaying the saved runs from the cache (72 replies the model wrote) found no reply that
  changed a number. It found a code bug instead: money was printed with Python's `:g`, which
  keeps 6 digits, so a Rs 21409.25 total was shown as "Rs 21409.2" (and Rs 10 lakh would be
  "1e+06"). Fixed with `bolorder/fmt.money` everywhere money is printed. Typed test and dev
  re-scored from the cache: unchanged (19/19, 38/38). The 4 read-backs with the corrected
  totals are no longer in the cache and fall back to the plain facts until re-run with a key.
- **Postgres checkpoints:** `CHECKPOINT_DB` may now be a `postgres://` URL; when it is unset and
  `DATABASE_URL` is Postgres, paused chats are kept there too. Tested against Postgres 16 in
  Docker: paused in one process, resumed and confirmed in a new one; restart tests for the
  clarify and owner-approval pauses pass on SQLite and Postgres
  (`TEST_POSTGRES_URL=... pytest tests/test_checkpoint_restart.py`). Not yet tried on Neon.
- `postgres://` addresses used to fail (`NoSuchModuleError`); both forms now map to psycopg 3.

## Shorter spoken read-back (2026-12-11)

- The voice reply to a read-back now says only how many items and the total, in the shop's
  language, built in code (`bolorder/fmt.spoken_read_back`); the text message still has the
  full list. Amounts are spoken as rupees and paise ("1229 rupees 76 paise"), not with a
  decimal point. 4 tests (`tests/test_spoken_reply.py`).
- Full image, Hindi note, current code mounted: Kokoro took 3.5-3.8 s for the 96-character
  summary (was 6.6-8.0 s for the 137-character list), so about 4 s per note without the LLM
  calls (was about 7 s). The first note after a cold start took 37 s while models loaded.
  Peak RAM in that 4-note run: 3.1 GB.
- Fed back through IndicConformer, the spoken amount came back as "एक हज़ार दो सौ उनतीस रुपये
  छिहत्तर पैसे" (1229 rupees 76 paise), so the numbers are spoken correctly. Gujarati voice
  goes to Sarvam and is untested.

## Docker (2026-12-10)

- `docker build .` (lite profile) works: 2.27 GB on disk, mostly LiteLLM, Streamlit's pyarrow
  and ffmpeg; no PyTorch. In a container the bot loaded the data, connected to Telegram and
  polled, using 126 MiB of RAM, so it fits Render's 512 MB free plan.
- `docker compose config` validates; bot and dashboard share the `state` volume.
- Added `.dockerignore`: without it a build uploaded the 2.6 GB `.venv` and 1 GB of models, and
  could copy `.env` into the image.
- Full-profile image (`--build-arg PROFILE=full`): 4.62 GB. Run with `--network none`, models
  mounted read-only, a Hindi voice note went through the real pipeline (local IndicConformer,
  e5 matching, read-back, Kokoro voice reply; only the LLM was a scripted stand-in):
  "भया तीन पेटें निम्बस मेरी सौ ग्राम वाला भेज दो" -> Nimbus Marie 100g, 144 units + 12 free.
  Transcripts matched the earlier host run word for word.
- Full profile cost: startup about 10 s at 1.0 GB RAM; peak 3.5 GB after speech has run, flat
  over 6 notes (no leak). Per note: transcription 0.4 s (3.3 s the first time, model load),
  Kokoro 6.6-8.0 s for a 137-character read-back. Plan for 4 GB of RAM.
- `docker-compose.yml` fixes: it mounted `models/` but did not set `INDIC_ASR_MODEL_DIR`, so
  IndicConformer would have downloaded 646 MB inside the container; and with no cache volume
  every new container would download the e5 model again. Both fixed (`hf-cache` volume).

## Written but not run here (needs your keys or accounts)

- Gemini fallback and Sarvam STT/TTS adapters (written against the SDK signatures). Without a
  Sarvam key, Gujarati voice notes go to Groq Whisper and Gujarati replies are text only.
- Webhook mode, the dashboard driving a live bot, Render deployment, Langfuse traces.

## Your steps, in order

1. **Keys:** copy `.env.example` to `.env`; add Groq, Telegram bot token, your owner chat id.
   Sarvam only if you want Gujarati voice.
2. **Smoke test:** `make bot`, `/register R-020`, send "do peti suraj premium kadak aadha kilo"
   as text, then as a voice note. Fix prompt wording if the understanding step stumbles.
3. **Aliases:** have Hindi and Gujarati speakers edit `data/products.csv` aliases (Gujarati
   forms are missing entirely). Add Devanagari spellings of English product words
   (सनफ्लावर, ग्लूकोज़): this is the biggest gap the voice test found.
4. **Record voice notes:** `eval/scripted/*.json` is a ready script of 57 messages with
   labels. Record each as `vn_101.ogg` (any audio format), then
   `python scripts/import_recordings.py <folder> --speaker S1 --noise shop` converts them
   into `eval/audio/` and writes the labels into `eval/labels/`. Add Gujarati and noisy notes
   to reach 60. Keep audio out of the public repo unless every speaker agrees.
5. **Evaluate:** `make eval-stt`, `make eval-matching`, dev sweep, choose thresholds, `make eval`
   once on test, `make report`.
6. **Deploy:** Render (lite) + Neon + Langfuse, or laptop + Cloudflare Quick Tunnel for demos.
7. **README numbers and a 2-minute demo video.**

## Deliberate changes from the build doc

- Match thresholds start at min score 0.85 and min margin 0.06 (the doc's 0.80 / 0.15 assumed
  a wider score spread than this scorer produces). Tune on dev.
- Fusion: a weighted 0..1 score drives decisions; RRF stays available for the ablation table.
  A size / price-point consistency check was added because it separates pack sizes reliably.
- Circular search uses BM25 over PDF lines instead of Chroma (smaller, and enough for three
  short PDFs). Chroma was removed from the dependencies.
- `products.csv` gained `strip_qty`; `orders.csv` and `order_lines.csv` hold the 8-week history.
- MCP: SDK 2.x renamed FastMCP to `MCPServer`; the server uses that.
- Kokoro voices: Hindi `hf_alpha`, English `af_heart`; Gujarati speech always uses Sarvam.
