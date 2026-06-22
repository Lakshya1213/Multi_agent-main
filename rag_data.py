import sys
import os
import sqlite3
from pathlib import Path

# Add RAG directory to sys.path
RAG_ROOT = Path(__file__).resolve().parent / "RAG"
if str(RAG_ROOT) not in sys.path:
    sys.path.insert(0, str(RAG_ROOT))

from live_assist.core.config import get_settings
from live_assist.providers.rag.factory import build_rag_retriever
from live_assist.retrieval.advanced_search import _chroma_collection
from live_assist.documents import paths

def show_summary():
    settings = get_settings()
    user_id = settings.live_feedback_user_id
    
    print("=" * 60)
    print("               RAG STATUS & INDEXED DATA")
    print("=" * 60)
    
    # 1. Check sqlite database
    db_path = Path(settings.live_feedback_sqlite_path)
    if not db_path.is_absolute():
        db_path = Path.cwd() / db_path
    
    print(f"SQLite DB: {db_path.name} ({'Exists' if db_path.exists() else 'Missing'})")
    if db_path.exists():
        try:
            conn = sqlite3.connect(db_path)
            cursor = conn.cursor()
            cursor.execute("SELECT filename, status, chunk_count, total_tokens, error FROM documents")
            rows = cursor.fetchall()
            print(f"Registered Documents ({len(rows)}):")
            for row in rows:
                print(f"  - Filename: {row[0]}")
                print(f"    Status:   {row[1]}")
                print(f"    Chunks:   {row[2]} | Tokens: {row[3]}")
                if row[4]:
                    print(f"    Error:    {row[4]}")
            conn.close()
        except Exception as e:
            print(f"  Error reading database: {e}")
    print("-" * 60)
    
    # 2. Check chunks folder
    chunks_folder = paths.chunks_dir()
    json_files = list(chunks_folder.glob("*.json"))
    print(f"Saved Chunks Directory: {chunks_folder}")
    print(f"  Files found: {len(json_files)}")
    for f in json_files:
        print(f"  - {f.name} ({f.stat().st_size / 1024:.1f} KB)")
    print("-" * 60)

    # 3. Check Chroma Vector Store
    try:
        collection = _chroma_collection(settings.rag_chroma_collection)
        count = collection.count()
        print(f"Chroma Vector DB Collection: '{settings.rag_chroma_collection}'")
        print(f"  Total Chunks Stored: {count}")
        
        # Get unique source filenames in Chroma
        results = collection.get(include=['metadatas'])
        unique_sources = set(meta['source_filename'] for meta in results['metadatas'] if 'source_filename' in meta)
        print(f"  Indexed Sources in Chroma: {list(unique_sources)}")
    except Exception as e:
        print(f"Chroma DB status: Error accessing Chroma: {e}")
    print("-" * 60)

    # 4. Check BM25 Index
    bm25_docs_path = paths.bm25_dir() / f"{settings.rag_bm25_index_name}.docs.json"
    print(f"BM25 Search Index: '{settings.rag_bm25_index_name}'")
    if bm25_docs_path.exists():
        try:
            import json
            docs = json.loads(bm25_docs_path.read_text(encoding="utf-8"))
            unique_bm25_sources = set(doc.get('source_filename') for doc in docs)
            print(f"  Total Chunks Indexed: {len(docs)}")
            print(f"  Indexed Sources in BM25: {list(unique_bm25_sources)}")
        except Exception as e:
            print(f"  Error reading BM25 index: {e}")
    else:
        print("  BM25 index files do not exist yet.")
    print("=" * 60)

def search_query(query: str):
    settings = get_settings()
    user_id = settings.live_feedback_user_id
    
    print(f"Initializing RAG Retriever (Mode: {settings.rag_retrieval_mode})...")
    retriever = build_rag_retriever(settings)
    
    print(f"Searching for: '{query}'")
    print("-" * 60)
    
    start_time = time.time()
    result = retriever.retrieve(query=query, user_id=user_id)
    duration = (time.time() - start_time) * 1000
    
    raw_chunks = result.raw_chunks or []
    print(f"Found {len(raw_chunks)} matching chunk(s) in {duration:.1f} ms:")
    print("-" * 60)
    
    for i, chunk in enumerate(raw_chunks, 1):
        filename = chunk.get("source_filename", "Unknown")
        page = chunk.get("page", "?")
        score = chunk.get("score")
        score_str = f"Score: {score:.4f}" if score is not None else ""
        source_type = chunk.get("source", "N/A")
        
        print(f"Chunk {i} | Source: {filename} (Page {page}) | {score_str} | Retrieved via: {source_type}")
        print(f"Text:\n{chunk.get('text', '').strip()}")
        print("-" * 60)

if __name__ == "__main__":
    import time
    if len(sys.argv) > 1:
        query = " ".join(sys.argv[1:])
        search_query(query)
    else:
        show_summary()
        print("\nTo run a query against the RAG system, pass your query as arguments:")
        print("Usage: python rag_data.py <your query>")
