import os
# --- STABILIZERS ---
os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"
os.environ["OMP_NUM_THREADS"] = "1"

import json
import pickle
import torch
import faiss
import numpy as np
from datasets import load_dataset
from sentence_transformers import SentenceTransformer
from rank_bm25 import BM25Okapi

OUTPUT_INDEX = "indices/healthcare_full.index"
OUTPUT_TEXTS = "indices/healthcare_full_texts.json"
OUTPUT_BM25 = "indices/healthcare_full_bm25.pkl"

def build_full_database():
    print("🚀 Starting FULL Knowledge Base Build (100k+ records)...")

    os.makedirs("indices", exist_ok=True)

    # 1. Force CPU to avoid the Segfault hardware conflict
    model = SentenceTransformer('all-MiniLM-L6-v2', device='cpu')

    # 2. Load the dataset (Streaming=True keeps memory usage low)
    print("📥 Downloading HealthCareMagic...")
    dataset = load_dataset("lavita/ChatDoctor-HealthCareMagic-100k", split='train', streaming=True)

    formatted_texts = []
    print("📝 Formatting all conversations...")
    for i, entry in enumerate(dataset):
        p = entry.get('input', '').strip()
        d = entry.get('output', '').strip()
        if p and d:
            # Consistent with your previous testing structure
            formatted_texts.append(f"Patient: {p}\nDoctor: {d}")

        if i % 10000 == 0 and i > 0:
            print(f"   Processed {i} records...")

    print(f"✅ Finished formatting {len(formatted_texts)} records.")

    print("🧠 Encoding Vectors (This will take a while on CPU, ~15-30 mins)...")
    # batch_size=32 helps keep the memory footprint stable
    embeddings = model.encode(formatted_texts, batch_size=32, show_progress_bar=True, device='cpu')

    print("🏗️ Building FAISS Index...")
    dimension = embeddings.shape[1]
    index = faiss.IndexFlatL2(dimension)
    index.add(np.array(embeddings).astype('float32'))

    print(f"💾 Saving {OUTPUT_INDEX}...")
    faiss.write_index(index, OUTPUT_INDEX)

    with open(OUTPUT_TEXTS, "w") as f:
        json.dump(formatted_texts, f)

    # Build BM25 index
    print("🔤 Building BM25 Index...")
    tokenized_corpus = [doc.lower().split() for doc in formatted_texts]
    bm25 = BM25Okapi(tokenized_corpus)
    with open(OUTPUT_BM25, "wb") as f:
        pickle.dump(bm25, f)

    print(f"\n✨ Success! {len(formatted_texts)} healthcare entries indexed")
    print(f"   FAISS: {OUTPUT_INDEX}")
    print(f"   BM25:  {OUTPUT_BM25}")

if __name__ == "__main__":
    build_full_database()
