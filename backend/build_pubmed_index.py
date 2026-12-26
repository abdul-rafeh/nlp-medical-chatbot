# 1. MAC STABILIZERS MUST BE THE ABSOLUTE FIRST LINES
import os
os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"
os.environ["OMP_NUM_THREADS"] = "1"
os.environ["TOKENIZERS_PARALLELISM"] = "false"
os.environ["OBJC_DISABLE_INITIALIZE_FORK_SAFETY"] = "YES"

# 2. NOW IMPORT THE REST
import json
import pickle
import faiss
import numpy as np
import torch
from sentence_transformers import SentenceTransformer
from rank_bm25 import BM25Okapi
from datasets import load_dataset

torch.set_num_threads(1)

# --- CONFIGURATION ---
OUTPUT_INDEX = "indices/pubmed_qa.index"
OUTPUT_TEXTS = "indices/pubmed_qa_texts.json"
OUTPUT_BM25 = "indices/pubmed_qa_bm25.pkl"

def build_pubmed_authority():
    print("🔬 Fetching PubMed QA Dataset (Gold Standard Subset)...")
    os.makedirs("indices", exist_ok=True)

    try:
        # Load the highly curated 'pqa_labeled' subset
        dataset = load_dataset("pubmed_qa", "pqa_labeled", split="train")
    except Exception as e:
        print(f"❌ Failed to load PubMed QA: {e}")
        return

    formatted_texts = []
    print("📑 Parsing PubMed academic literature...")

    # Limit to 1000 records to protect the CPU
    for i, row in enumerate(dataset):
        if i >= 1000:
            break

        question = row['question']
        # Context is usually a list of strings, grab the first main chunk
        context = row['context']['contexts'][0] if row['context']['contexts'] else "No context."
        answer = row['long_answer']

        entry = f"RESEARCH QUESTION: {question}\nCLINICAL CONTEXT: {context[:400]}...\nCONCLUSION: {answer[:400]}..."
        formatted_texts.append(entry)

    print(f"✅ Processed {len(formatted_texts)} PubMed abstracts.")

    print("🧠 Encoding PubMed vectors (Single Thread Mode)...")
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

    print(f"\n✨ Success! {len(formatted_texts)} PubMed entries indexed")
    print(f"   FAISS: {OUTPUT_INDEX}")
    print(f"   BM25:  {OUTPUT_BM25}")

if __name__ == "__main__":
    build_pubmed_authority()
