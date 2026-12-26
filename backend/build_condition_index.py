# 1. MAC STABILIZERS MUST BE THE ABSOLUTE FIRST LINES
import os
os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"
os.environ["OMP_NUM_THREADS"] = "1"
os.environ["TOKENIZERS_PARALLELISM"] = "false"
os.environ["OBJC_DISABLE_INITIALIZE_FORK_SAFETY"] = "YES"

# 2. NOW IMPORT THE REST
import json
import pickle
import requests
import faiss
import numpy as np
import re
import torch
from sentence_transformers import SentenceTransformer
from rank_bm25 import BM25Okapi
import xml.etree.ElementTree as ET

torch.set_num_threads(1)

# --- CONFIGURATION ---
# Maxing out the NIH database (returns up to ~1100 English health topics)
NIH_URL = "https://wsearch.nlm.nih.gov/ws/query?db=healthTopics&term=all&retmax=1100"
OUTPUT_INDEX = "indices/condition_authority.index"
OUTPUT_TEXTS = "indices/condition_authority_texts.json"
OUTPUT_BM25 = "indices/condition_authority_bm25.pkl"

def build_condition_authority():
    print("🏥 Fetching official MedlinePlus health topics...")
    os.makedirs("indices", exist_ok=True)

    try:
        response = requests.get(NIH_URL)
        response.raise_for_status()
        root = ET.fromstring(response.content)
    except Exception as e:
        print(f"❌ Failed to fetch NIH data: {e}")
        return

    formatted_texts = []

    print("📑 Parsing NIH structured data...")
    # The XML structure for wsearch uses 'document' and 'content' tags
    for doc in root.findall('.//document'):
        title = "Unknown"
        summary = "No summary available."

        for content in doc.findall('content'):
            name = content.get('name')
            if name == 'title':
                title = content.text
            elif name == 'FullSummary':
                summary = content.text

        if title != "Unknown":
            # Strip HTML tags
            clean_summary = re.sub('<[^<]+>', '', summary) if summary else ""
            entry = f"CONDITION: {title}\nSUMMARY: {clean_summary[:800]}..."
            formatted_texts.append(entry)

    print(f"✅ Processed {len(formatted_texts)} official health conditions.")

    print("🧠 Encoding Condition vectors (Single Thread Mode)...")
    model = SentenceTransformer('all-MiniLM-L6-v2', device='cpu')

    # Safe batching for Mac memory management
    embeddings = model.encode(formatted_texts, batch_size=8, show_progress_bar=True)

    print("🏗️ Building FAISS Index...")
    dimension = embeddings.shape[1]
    index = faiss.IndexFlatL2(dimension)
    index.add(np.array(embeddings).astype('float32'))

    faiss.write_index(index, OUTPUT_INDEX)
    with open(OUTPUT_TEXTS, "w") as f:
        json.dump(formatted_texts, f)

    # Build BM25 index
    print("🔤 Building BM25 Index...")
    tokenized_corpus = [doc.lower().split() for doc in formatted_texts]
    bm25 = BM25Okapi(tokenized_corpus)
    with open(OUTPUT_BM25, "wb") as f:
        pickle.dump(bm25, f)

    print(f"\n✨ Success! {len(formatted_texts)} conditions indexed")
    print(f"   FAISS: {OUTPUT_INDEX}")
    print(f"   BM25:  {OUTPUT_BM25}")

if __name__ == "__main__":
    build_condition_authority()
