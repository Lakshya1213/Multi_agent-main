import sys
from pathlib import Path

# Add RAG directory to sys.path
RAG_ROOT = Path(__file__).resolve().parent / "RAG"
if str(RAG_ROOT) not in sys.path:
    sys.path.insert(0, str(RAG_ROOT))

from live_assist.ingestion.pipeline import ingest_pdf
from live_assist.core.config import get_settings

def main():
    if len(sys.argv) < 2:
        print("Usage: python ingest.py <pdf_path>")
        sys.exit(1)
        
    pdf_path = Path(sys.argv[1])
    if not pdf_path.exists():
        print(f"Error: file not found: {pdf_path}")
        sys.exit(1)
        
    settings = get_settings()
    user_id = settings.live_feedback_user_id
    document_id = "default_doc"
    source_filename = pdf_path.name
    
    print(f"Starting ingestion of {source_filename} for user {user_id}...")
    result = ingest_pdf(
        pdf_path=pdf_path,
        user_id=user_id,
        document_id=document_id,
        source_filename=source_filename,
        on_progress=lambda stage, msg: print(f"[{stage.upper()}] {msg}")
    )
    print("Ingestion Result:", result)

if __name__ == "__main__":
    main()
