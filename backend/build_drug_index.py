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
import torch
from sentence_transformers import SentenceTransformer
from rank_bm25 import BM25Okapi

torch.set_num_threads(1)

# --- CONFIGURATION ---
OUTPUT_INDEX = "indices/drug_authority.index"
OUTPUT_TEXTS = "indices/drug_authority_texts.json"
OUTPUT_BM25 = "indices/drug_authority_bm25.pkl"

# Common drugs to ensure coverage
PRIORITY_DRUGS = [
    "metformin", "lisinopril", "atorvastatin", "levothyroxine", "amlodipine",
    "omeprazole", "losartan", "gabapentin", "hydrochlorothiazide", "sertraline",
    "metoprolol", "simvastatin", "montelukast", "escitalopram", "rosuvastatin",
    "bupropion", "furosemide", "pantoprazole", "acetaminophen", "ibuprofen",
    "aspirin", "prednisone", "tramadol", "clopidogrel", "carvedilol",
    "trazodone", "fluoxetine", "alprazolam", "duloxetine", "venlafaxine",
    "amoxicillin", "azithromycin", "ciprofloxacin", "doxycycline", "insulin",
    "albuterol", "fluticasone", "warfarin", "citalopram", "pravastatin"
]

def fetch_drug_by_name(drug_name):
    """Fetch FDA label for a specific drug by generic name."""
    url = f"https://api.fda.gov/drug/label.json?search=openfda.generic_name:{drug_name}&limit=1"
    try:
        response = requests.get(url, timeout=10)
        if response.status_code == 200:
            data = response.json()
            if data.get('results'):
                return data['results'][0]
    except Exception as e:
        print(f"  ⚠️ Could not fetch {drug_name}: {e}")
    return None

def fetch_bulk_drugs(skip=0, limit=1000):
    """Fetch bulk FDA drug labels with pagination."""
    url = f"https://api.fda.gov/drug/label.json?limit={limit}&skip={skip}"
    try:
        response = requests.get(url, timeout=30)
        if response.status_code == 200:
            return response.json().get('results', [])
    except Exception as e:
        print(f"  ⚠️ Bulk fetch failed at skip={skip}: {e}")
    return []

def format_record(record):
    """Format an FDA record into a searchable text entry."""
    brand_name = record.get('openfda', {}).get('brand_name', ['Unknown'])[0]
    generic_name = record.get('openfda', {}).get('generic_name', [''])[0]
    usage = record.get('indications_and_usage', ['N/A'])[0]
    dosage = record.get('dosage_and_administration', ['N/A'])[0]
    warnings = record.get('warnings', ['N/A'])[0]
    side_effects = record.get('adverse_reactions', ['N/A'])[0]
    contraindications = record.get('contraindications', ['N/A'])[0]

    if brand_name == 'Unknown' and not generic_name:
        return None

    entry = f"DRUG: {brand_name}"
    if generic_name:
        entry += f" ({generic_name})"
    entry += f"\nINDICATIONS: {usage[:500]}"
    entry += f"\nDOSAGE: {dosage[:500]}"
    entry += f"\nSIDE EFFECTS: {side_effects[:800]}"
    entry += f"\nWARNINGS: {warnings[:500]}"
    entry += f"\nCONTRAINDICATIONS: {contraindications[:300]}"
    return entry

def build_drug_authority():
    print("💊 Building FDA Drug Authority Index...")
    print("="*50)

    os.makedirs("indices", exist_ok=True)

    formatted_texts = []
    seen_drugs = set()

    # Step 1: Fetch priority drugs first
    print(f"\n📌 Fetching {len(PRIORITY_DRUGS)} priority drugs...")
    for drug_name in PRIORITY_DRUGS:
        record = fetch_drug_by_name(drug_name)
        if record:
            entry = format_record(record)
            if entry:
                formatted_texts.append(entry)
                seen_drugs.add(drug_name.lower())
                print(f"  ✅ {drug_name}")
        else:
            print(f"  ❌ {drug_name} - not found")

    print(f"\n✅ Got {len(formatted_texts)} priority drugs")

    # Step 2: Fetch bulk drugs (paginate through 3000 total)
    print("\n📑 Fetching bulk FDA labels...")
    for skip in [0, 1000, 2000]:
        print(f"  Fetching records {skip}-{skip+1000}...")
        records = fetch_bulk_drugs(skip=skip, limit=1000)

        for record in records:
            generic = record.get('openfda', {}).get('generic_name', [''])[0].lower()
            if generic and generic not in seen_drugs:
                entry = format_record(record)
                if entry:
                    formatted_texts.append(entry)
                    seen_drugs.add(generic)

    print(f"\n✅ Total: {len(formatted_texts)} unique drug entries")

    # Step 3: Encode and build index
    print("\n🧠 Encoding vectors (this may take a minute)...")
    model = SentenceTransformer('all-MiniLM-L6-v2', device='cpu')
    embeddings = model.encode(formatted_texts, batch_size=8, show_progress_bar=True)

    print("🏗️ Building FAISS Index...")
    dimension = embeddings.shape[1]
    index = faiss.IndexFlatL2(dimension)
    index.add(np.array(embeddings).astype('float32'))

    faiss.write_index(index, OUTPUT_INDEX)
    with open(OUTPUT_TEXTS, "w") as f:
        json.dump(formatted_texts, f)

    # Step 4: Build BM25 index
    print("🔤 Building BM25 Index...")
    tokenized_corpus = [doc.lower().split() for doc in formatted_texts]
    bm25 = BM25Okapi(tokenized_corpus)
    with open(OUTPUT_BM25, "wb") as f:
        pickle.dump(bm25, f)

    print(f"\n✨ Success! {len(formatted_texts)} drugs indexed")
    print(f"   FAISS: {OUTPUT_INDEX}")
    print(f"   BM25:  {OUTPUT_BM25}")

if __name__ == "__main__":
    build_drug_authority()
