import argparse
import json
from pathlib import Path

from docx import Document

from graph.workflow import build_live_assist_graph


DEFAULT_TRANSCRIPT = r"C:\Users\Lenovo\Downloads\Finideas_1319_transcript4 (1).docx"


def extract_text_from_docx(file_path):
    doc = Document(file_path)
    lines = []

    for para in doc.paragraphs:
        text = para.text.strip()
        if text:
            lines.append(text)

    return "\n".join(lines)


def split_transcript_into_turns(text):
    turns = []
    current_raw_speaker = None

    for raw_line in text.splitlines():
        line = raw_line.strip().replace("\xa0", " ")

        if not line:
            continue

        lower_line = line.lower().strip()

        if lower_line.startswith("speaker 1"):
            current_raw_speaker = "Speaker 1"
            continue

        if lower_line.startswith("speaker 2"):
            current_raw_speaker = "Speaker 2"
            continue

        if lower_line.startswith("advisor:"):
            turns.append({
                "speaker": "advisor",
                "raw_speaker": "Advisor",
                "text": line.split(":", 1)[1].strip(),
            })
            continue

        if lower_line.startswith("customer:"):
            turns.append({
                "speaker": "customer",
                "raw_speaker": "Customer",
                "text": line.split(":", 1)[1].strip(),
            })
            continue

        # Skip timestamp-only lines like "0:00 - 0:01".
        if "-" in line and ":" in line and any(ch.isdigit() for ch in line):
            continue

        if current_raw_speaker and len(line) > 1:
            turns.append({
                "speaker": "",
                "raw_speaker": current_raw_speaker,
                "text": line,
            })

    return turns


def initial_state(
    turn,
    previous_stage,
    checklist_status_by_stage,
    asked_checklist_items_by_stage,
    conversation_window,
    speaker_role_by_raw,
    session_id
):
    return {
        "speaker": turn["speaker"],
        "raw_speaker": turn.get("raw_speaker"),
        "speaker_role_by_raw": speaker_role_by_raw,
        "transcript": turn["text"],
        "speaker_route": None,
        "previous_stage": previous_stage,
        "previous_stage_before_detection": None,
        "checklist_status_by_stage": checklist_status_by_stage,
        "asked_checklist_items_by_stage": asked_checklist_items_by_stage,
        "conversation_window": conversation_window,
        "session_id": session_id,
        "stage_detection": None,
        "active_stage": None,
        "checklist": None,
        "stage_completed": False,
        "next_best_question": None,
        "rag": None,
        "rag_answer": None,
        "rag_context": None,
        "rag_top_chunks": [],
        "rag_metadata": None,
        "stage_pitch": None,
        "suggested_question": None,
        "llm_usage": None,
        "result": None,
    }


def summarize_result(index, turn, result):
    checklist = result.get("checklist") or {}
    rag = result.get("rag") or {}

    return {
        "turn": index,
        "speaker": result.get("speaker") or turn["speaker"],
        "route": result.get("speaker_route"),
        "text": turn["text"],
        "previous_stage": result.get("previous_stage_before_detection"),
        "active_stage": result.get("active_stage"),
        "stage_changed": (
            result.get("previous_stage_before_detection") is not None
            and result.get("previous_stage_before_detection") != result.get("active_stage")
        ),
        "stage_pitch": result.get("stage_pitch"),
        "next_best_question": result.get("next_best_question"),
        "suggested_question": result.get("suggested_question"),
        "stage_completed": result.get("stage_completed"),
        "checklist_completion_percent": checklist.get("completion_percent"),
        "covered_items": checklist.get("covered_items", []),
        "missing_items": checklist.get("missing_items", []),
        "rag_status": rag.get("status"),
        "rag_answer": result.get("rag_answer"),
        "rag_top_chunks": result.get("rag_top_chunks", []),
        "rag_metadata": result.get("rag_metadata"),
    }


def write_text_report(path, results):
    with path.open("w", encoding="utf-8") as f:
        for item in results:
            f.write("=" * 90 + "\n")
            f.write(f"TURN {item['turn']}\n")
            f.write(f"Speaker: {item['speaker']}\n")
            f.write(f"Route: {item['route']}\n")
            f.write(f"Text: {item['text']}\n\n")
            f.write("Stage\n")
            f.write(f"  Previous: {item['previous_stage']}\n")
            f.write(f"  Active: {item['active_stage']}\n")
            f.write(f"  Changed: {item['stage_changed']}\n")
            f.write(f"  Completed: {item['stage_completed']}\n")
            f.write(f"  Checklist completion: {item['checklist_completion_percent']}%\n")
            f.write(f"  Covered: {', '.join(item['covered_items']) or 'None'}\n")
            f.write(f"  Missing: {', '.join(item['missing_items']) or 'None'}\n")
            f.write(f"  Next best question: {item['next_best_question']}\n")
            f.write(f"  Suggested question: {item['suggested_question']}\n")
            f.write(f"  Stage pitch: {json.dumps(item['stage_pitch'], ensure_ascii=False)}\n\n")
            f.write("RAG\n")
            f.write(f"  Status: {item['rag_status']}\n")
            f.write(f"  Answer: {item['rag_answer']}\n")
            f.write(f"  Metadata: {json.dumps(item['rag_metadata'], ensure_ascii=False)}\n")
            if item["rag_top_chunks"]:
                f.write("  Top chunks:\n")
                for chunk_index, chunk in enumerate(item["rag_top_chunks"], start=1):
                    chunk_text = " ".join(str(chunk).split())
                    f.write(f"    {chunk_index}. {chunk_text[:250]}\n")
            f.write("\n")


def main():
    parser = argparse.ArgumentParser(description="Run the live-assist graph on a DOCX transcript.")
    parser.add_argument("--file", default=DEFAULT_TRANSCRIPT, help="Path to transcript DOCX.")
    parser.add_argument("--max-turns", type=int, default=10, help="Number of turns to process. Use 0 for all turns.")
    args = parser.parse_args()

    transcript_path = Path(args.file)
    text = extract_text_from_docx(transcript_path)
    turns = split_transcript_into_turns(text)

    if not turns:
        raise ValueError("No transcript turns found. Expected Speaker 1/Speaker 2 or Advisor:/Customer: lines.")

    selected_turns = turns if args.max_turns == 0 else turns[:args.max_turns]
    app = build_live_assist_graph()

    previous_stage = None
    checklist_status_by_stage = {}
    asked_checklist_items_by_stage = {}
    conversation_window = []
    speaker_role_by_raw = {}
    results = []

    for index, turn in enumerate(selected_turns, start=1):
        result = app.invoke(
            initial_state(
                turn,
                previous_stage,
                checklist_status_by_stage,
                asked_checklist_items_by_stage,
                conversation_window,
                speaker_role_by_raw,
                session_id="docx_transcript_test",
            )
        )

        results.append(summarize_result(index, turn, result))

        previous_stage = result.get("active_stage") or previous_stage
        checklist_status_by_stage = result.get("checklist_status_by_stage", {})
        asked_checklist_items_by_stage = result.get("asked_checklist_items_by_stage", asked_checklist_items_by_stage)
        conversation_window = result.get("conversation_window", [])
        speaker_role_by_raw = result.get("speaker_role_by_raw", speaker_role_by_raw)

        print(
            f"Turn {index}: {turn['speaker']} -> {result.get('speaker_route')} "
            f"stage={result.get('active_stage')} rag={((result.get('rag') or {}).get('status'))}"
        )

    json_path = Path("transcript_graph_output2.json")
    txt_path = Path("transcript_graph_output.txt")

    json_path.write_text(json.dumps(results, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    write_text_report(txt_path, results)

    print()
    print(f"Total turns detected: {len(turns)}")
    print(f"Turns processed: {len(selected_turns)}")
    print(f"Saved: {json_path}")
    print(f"Saved: {txt_path}")


if __name__ == "__main__":
    main()
