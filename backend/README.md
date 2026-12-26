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

The [backend assets release](https://github.com/abdul-rafeh/nlp-medical-chatbot/releases/tag/backend-assets-v1) contains both fine-tuned models and the FDA, MedlinePlus, and PubMedQA indexes. See [model and retrieval sources](third-party/README.md) for attribution.

Each index uses a matching `.index` and `_texts.json` pair, with an optional `_bm25.pkl` file for hybrid retrieval. Use only trusted artifacts because the BM25 loader reads Python pickle files. The release uses MedlinePlus for general retrieval. If you already have the original `healthcare_full` index, adding its files under `indices/` enables the original HealthCareMagic route.

## Run locally

Use Python 3.11. From the repository root:

```bash
cd backend
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

From `backend/`, download the release archive in nine parts, reassemble it, and verify the checksum before extracting:

```bash
(
  set -e
  asset_url=https://github.com/abdul-rafeh/nlp-medical-chatbot/releases/download/backend-assets-v1
  archive=mediassist-backend-assets-v1.tar.gz
  curl -fLO "$asset_url/mediassist-backend-assets-v1.sha256"
  for part in aa ab ac ad ae af ag ah ai; do
    curl -fLO "$asset_url/$archive.part-$part"
  done
  cat "$archive".part-a[a-i] > "$archive"
  shasum -a 256 -c mediassist-backend-assets-v1.sha256
  tar -xzf "$archive"
)
```

Set `OPENAI_API_KEY` in your shell environment, then start the server from this directory:

```bash
python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

The API key stays on the server. Set `TRANSCRIPTION_MODEL` to override the default. The iOS simulator can use the default app URL, `http://localhost:8000`. To test from a physical device, bind to a reachable interface on a trusted development network and point the app at the host address. This capstone service includes a development dashboard and has no built-in authentication. Use synthetic inputs for demos.

Run the backend helper tests from the repository root:

```bash
MEDIASSIST_BACKEND="$PWD/backend" python3 -m unittest discover -s tests -v
```

## Build retrieval indices

The release includes the three authority indexes. To rebuild an index, install `requirements-indexing.txt`, create `indices/`, and run the corresponding builder from this directory. The scripts fetch source data and can overwrite existing output files. The HealthCareMagic dataset card gives no redistribution license, so the release excludes its patient-conversation index. If you have permission to use that dataset, you can build this optional index locally.

| Script | Output basename |
| --- | --- |
| `build_drug_index.py` | `drug_authority` |
| `build_condition_index.py` | `condition_authority` |
| `build_pubmed_index.py` | `pubmed_qa` |
| `build_new_db.py` | `healthcare_full` |

`build_faiss.py` is an earlier PubMed builder retained for reference. These scripts build retrieval assets. Training the two classifiers requires a separate training workflow and corpus.
