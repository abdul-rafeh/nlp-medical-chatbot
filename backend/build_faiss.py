import os
import multiprocessing as mp

# --- THE ULTIMATE MACOS OVERRIDES ---
os.environ["TOKENIZERS_PARALLELISM"] = "false"
os.environ["OMP_NUM_THREADS"] = "1"
os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE" # Stops C++ library collisions

import json
import faiss
import numpy as np
from datasets import load_dataset
from sentence_transformers import SentenceTransformer

if __name__ == '__main__':
    # Forces macOS to use safe background threading
    mp.set_start_method('spawn', force=True)

    print("1. Downloading PubMed QA Dataset...")
    dataset = load_dataset("pubmed_qa", "pqa_labeled", split="train[:1000]")

    print("2. Formatting the Medical Facts...")
    faiss_texts = []
    for item in dataset:
        context = " ".join(item['context']['contexts'])
        conclusion = item['long_answer']
        full_fact = f"Context: {context} Conclusion: {conclusion}"
        faiss_texts.append(full_fact)

    print(f"Loaded {len(faiss_texts)} medical facts.")

    print("3. Initializing the Vectorizer (CPU Safe Mode)...")
    vectorizer = SentenceTransformer('all-MiniLM-L6-v2', device='cpu')

    print("4. Converting Text to Math Vectors (This might take a minute)...")
    embeddings = vectorizer.encode(faiss_texts, show_progress_bar=True)

    embeddings_array = np.array(embeddings).astype('float32')

    print("5. Building the FAISS Database...")
    vector_dimension = embeddings_array.shape[1]
    index = faiss.IndexFlatL2(vector_dimension)
    index.add(embeddings_array)

    print("6. Saving to Disk...")
    faiss.write_index(index, "pubmed_qa.index")

    with open("pubmed_qa_texts.json", "w") as f:
        json.dump(faiss_texts, f)

    print("✅ SUCCESS! 'pubmed_qa.index' and 'pubmed_qa_texts.json' have been created.")
