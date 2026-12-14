.PHONY: install install-full test test-models lint data models validate-labels eval-stt eval-matching eval eval-scripted eval-voice report bot dashboard mcp up

install:
	pip install -e ".[dev,lite]"

install-full:
	pip install torch torchaudio torchcodec --index-url https://download.pytorch.org/whl/cpu
	pip install -e ".[dev,full]"

test:
	pytest -q

test-models:
	RUN_MODEL_TESTS=1 pytest -q -s tests/test_models_real.py

lint:
	ruff check .

data:
	python scripts/make_mock_data.py

models:
	python scripts/download_models.py

validate-labels:
	python eval/validate_labels.py eval/labels

eval-scripted:                 # 57 typed messages with labels; needs GROQ_API_KEY
	python scripts/check_scripted_set.py eval/scripted
	LLM_CACHE_DIR=eval/cache/llm python eval/run_e2e.py --labels eval/scripted --split dev
	LLM_CACHE_DIR=eval/cache/llm python eval/run_e2e.py --labels eval/scripted --split test

eval-voice:                    # 21 Hindi messages spoken by Kokoro -> STT -> full flow
	LLM_CACHE_DIR=eval/cache/llm python eval/run_voice_synth.py --engines indicconformer

eval-stt:
	python eval/run_stt.py --engines groq_whisper,sarvam,indicconformer

eval-matching:
	python eval/run_matching.py

eval:
	LLM_CACHE_DIR=eval/cache/llm python eval/run_e2e.py --split test

report:
	python eval/report.py

bot:
	python bot/telegram_bot.py

dashboard:
	streamlit run dashboard/app.py

mcp:
	python mcp_server/server.py

up:
	docker compose up --build
