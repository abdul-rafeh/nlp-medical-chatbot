# MediAssist FastAPI backend

This service loads the capstone's two clinical classifiers, retrieves documents from local indices, and calls OpenAI for answer generation and transcription. The mobile app uses `POST /predict/stream` for answers and `POST /transcribe` for voice questions. FastAPI serves API documentation at `/docs`.

## Model and retrieval files

| Artifact | Expected location relative to this directory | Role |
| --- | --- | --- |
| Model A | `Model_A_Router/model.safetensors` | Fine-tuned Bio-ClinicalBERT seven-class router |
| Model B | `Model_B_Specialist_V4/model.safetensors` | Fine-tuned Bio-ClinicalBERT binary specialist |
| Embedding model | `sentence-transformers/all-MiniLM-L6-v2` | Downloaded through Sentence Transformers on first use if uncached |
| Retrieval indices | `indices/` | FAISS indices, corresponding text records, and optional BM25 indices |
| Generation and transcription | OpenAI API | GPT-4o mini for chat and `gpt-transcribe` by default for audio |

Each trained model directory also needs its original `config.json`, `tokenizer.json`, and `tokenizer_config.json`. Each model directory is about 414 MiB and the retrieval directory is about 429 MiB. The checkpoints and dataset-derived files are distributed separately from this source tree. If you have the original capstone checkout, copy or symlink the two model directories and `indices/` from its `backend/` directory.

The service expects index basenames `healthcare_full`, `drug_authority`, `condition_authority`, and `pubmed_qa`. Each uses a matching `.index` and `_texts.json` pair, with an optional `_bm25.pkl` file for hybrid retrieval. Use only trusted artifacts. The BM25 loader reads local Python pickle files. The archived root-level `healthcare.index` and `healthcare_texts.json` are unused by this service.

## Run locally

Use Python 3.11. From the repository root:

```bash
cd backend
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Place the checkpoints and indices at the paths above. Set `OPENAI_API_KEY` in your shell environment, then start the server from this directory:

```bash
python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

The API key stays on the server. Set `TRANSCRIPTION_MODEL` to override the default. The iOS simulator can use the default app URL, `http://localhost:8000`. To test from a physical device, bind to a reachable interface on a trusted development network and point the app at the host address. This capstone service includes a development dashboard and has no built-in authentication. Use synthetic inputs for demos.

Run the backend helper tests from the repository root:

```bash
MEDIASSIST_BACKEND="$PWD/backend" python3 -m unittest discover -s tests -v
```

## Build retrieval indices

Install `requirements-indexing.txt`, create `indices/`, and run the corresponding builder from this directory. The scripts fetch source data and can overwrite existing output files.

| Script | Output basename |
| --- | --- |
| `build_drug_index.py` | `drug_authority` |
| `build_condition_index.py` | `condition_authority` |
| `build_pubmed_index.py` | `pubmed_qa` |
| `build_new_db.py` | `healthcare_full` |

`build_faiss.py` is an earlier PubMed builder retained for reference. These scripts build retrieval assets. Training the two classifiers requires a separate training workflow and corpus.
