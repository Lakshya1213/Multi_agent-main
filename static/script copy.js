const tabs = document.querySelectorAll(".tab");
const pasteTab = document.getElementById("pasteTab");
const uploadTab = document.getElementById("uploadTab");
const fileInput = document.getElementById("fileInput");
const fileName = document.getElementById("fileName");
const analyzeBtn = document.getElementById("analyzeBtn");
const results = document.getElementById("results");
const newAnalysisBtn = document.getElementById("newAnalysisBtn");
const transcriptInput = document.getElementById("transcriptInput");
const refreshPlaybookBtn = document.getElementById("refreshPlaybookBtn");
const refreshDocumentsBtn = document.getElementById("refreshDocumentsBtn");
const kbFileInput = document.getElementById("kbFileInput");
const kbFileName = document.getElementById("kbFileName");
const uploadKbBtn = document.getElementById("uploadKbBtn");
const kbUploadStatus = document.getElementById("kbUploadStatus");

let selectedFile = null;
let selectedKbFile = null;

const sampleExamples = [
  {
    speaker: "advisor",
    text: "Good afternoon, this is Mahesh calling from Fin Ideas. I wanted to speak with Joicy, sir.",
  },
  {
    speaker: "advisor",
    text: "You are interested in our Fin Raster strategy, where we provide hedging solutions for existing mutual fund and equity portfolios. Is this a good time to discuss?",
  },
  {
    speaker: "customer",
    text: "Yes. I saw some YouTube videos and wanted to know the minimum amount needed for investment.",
  },
  {
    speaker: "advisor",
    text: "We run two kinds of models. In the advisory model, we create a new portfolio using Nifty ETF and Nifty futures, and hedge it with December put options of the Nifty.",
  },
  {
    speaker: "advisor",
    text: "The minimum investment is one lot of Nifty, which comes to around 16 lakh rupees at present.",
  },
  {
    speaker: "customer",
    text: "Okay.",
  },
  {
    speaker: "advisor",
    text: "Out of the 16 lakh, around 10 percent, that is 1.6 lakh, is used for futures and options for the full year.",
  },
  {
    speaker: "advisor",
    text: "Using this 1.6 lakh, we create a position equivalent to 16 lakh in Nifty, which is downside protected.",
  },
  {
    speaker: "advisor",
    text: "To recover this cost, the remaining funds are parked in fixed income instruments ranging from 7.5% to 14-15%. You get around 9-10% back from there.",
  },
  {
    speaker: "advisor",
    text: "The maximum risk in this scenario is less than 2%. Even if the market goes down by 50%, you are not expected to lose more than 2% on the entire 16 lakh investment.",
  },
  {
    speaker: "customer",
    text: "So 16 lakh is the minimum amount needed for an investor, right?",
  },
  {
    speaker: "advisor",
    text: "Yes. If you can create a 16 lakh position using just 10 percent funds, you may manage the remaining 90 percent yourself, but only if you can generate more than 9 percent annual returns.",
  },
  {
    speaker: "advisor",
    text: "If you are not sure about generating that return yourself, it is better to invest the full 16 lakh and protect the downside.",
  },
  {
    speaker: "customer",
    text: "You said from 16 lakh, 10 percent goes into futures and options, right?",
  },
  {
    speaker: "advisor",
    text: "Yes. We buy one lot of futures and one lot of put options for the year.",
  },
  {
    speaker: "customer",
    text: "And how much do you invest in ETF?",
  },
  {
    speaker: "advisor",
    text: "In one lot, we do not buy the Nifty ETF. You can buy Nifty ETF for 4-5 lakh also, but protection is not available for 4 lakh. Protection is available directly for 16 lakh.",
  },
  {
    speaker: "advisor",
    text: "The objective of creating one lot, or 16 lakh exposure, is met using Nifty futures. One lot of Nifty futures gives equivalent market exposure.",
  },
];

const sampleButtons = document.querySelectorAll(".sample-btn");

sampleButtons.forEach((button) => {
  button.addEventListener("click", () => {
    const index = Number(button.dataset.index);
    const example = sampleExamples[index];

    document.getElementById("speakerSelect").value = formatSpeakerValue(
      example.speaker,
    );

    transcriptInput.value = example.text;

    tabs.forEach((btn) => btn.classList.remove("active"));
    document.querySelector('[data-tab="paste"]').classList.add("active");

    pasteTab.classList.add("active");
    uploadTab.classList.remove("active");
  });
});

// ------------------------------
// Tab Switching
// ------------------------------
tabs.forEach((tab) => {
  tab.addEventListener("click", () => {
    tabs.forEach((btn) => btn.classList.remove("active"));
    tab.classList.add("active");

    const selectedTab = tab.dataset.tab;

    if (selectedTab === "paste") {
      pasteTab.classList.add("active");
      uploadTab.classList.remove("active");
    } else {
      uploadTab.classList.add("active");
      pasteTab.classList.remove("active");
    }
  });
});

// ------------------------------
// File Upload UI
// ------------------------------
fileInput.addEventListener("change", () => {
  if (fileInput.files.length > 0) {
    selectedFile = fileInput.files[0];
    fileName.textContent = `Selected file: ${selectedFile.name}`;
  } else {
    selectedFile = null;
    fileName.textContent = "No file selected";
  }
});

if (kbFileInput) {
  kbFileInput.addEventListener("change", () => {
    if (kbFileInput.files.length > 0) {
      selectedKbFile = kbFileInput.files[0];
      kbFileName.textContent = `Selected knowledge-base PDF: ${selectedKbFile.name}`;
    } else {
      selectedKbFile = null;
      kbFileName.textContent = "No knowledge-base PDF selected";
    }
  });
}

// ------------------------------
// Analyze Conversation
// ------------------------------
analyzeBtn.addEventListener("click", async () => {
  const speaker = document.getElementById("speakerSelect").value;
  const transcript = transcriptInput.value;
  const isUploadTab = uploadTab.classList.contains("active");

  analyzeBtn.textContent = "Analyzing...";
  analyzeBtn.disabled = true;

  try {
    let response;

    if (isUploadTab) {
      if (!selectedFile) {
        alert("Please upload a file first.");
        resetAnalyzeButton();
        return;
      }

      const formData = new FormData();
      formData.append("file", selectedFile);
      formData.append(
        "speaker_1_role",
        document.getElementById("speaker1Role")?.value || "customer",
      );
      formData.append(
        "speaker_2_role",
        document.getElementById("speaker2Role")?.value || "advisor",
      );

      response = await fetch("/upload", {
        method: "POST",
        body: formData
      });

    } else {
      if (!transcript.trim()) {
        alert("Please enter transcript first.");
        resetAnalyzeButton();
        return;
      }

      response = await fetch("/analyze", {
        method: "POST",
        headers: {
          "Content-Type": "application/json"
        },
        body: JSON.stringify({
          speaker: speaker.toLowerCase(),
          transcript: transcript
        })
      });
    }

    if (!response.ok) {
      throw new Error("API request failed");
    }

    const backendData = await response.json();
    console.log("Backend Result:", backendData);

    if (backendData.error) {
      alert(backendData.error);
      resetAnalyzeButton();
      return;
    }

    let uiResult;

    // Upload response
    if (backendData.final_result) {
      uiResult = backendData.final_result;
    }
    // Normal /analyze response
    else {
      uiResult = backendData;
    }

    const displayResult = normalizeResult(uiResult);
    console.log("UI Result:", displayResult);

    updateAgentOutput(displayResult);
    updateChecklist(displayResult);
    updateOutputAnalysis(displayResult);
    updateSummary(displayResult);
    updateAssistEvents(displayResult);
    updateRetrievalMeta(displayResult);
    loadPlaybookSuggestions();

    // For uploaded file: show all processed turns
    if (backendData.turn_results) {
      updateUploadedTurnHistory(backendData.turn_results);
      renderTurnByTurnAnalysis(backendData.turn_results);
    } else {
      updateConversationHistory(displayResult.conversation_window);
      renderTurnByTurnAnalysis([]);
    }

    results.classList.remove("hidden");

    results.scrollIntoView({
      behavior: "smooth"
    });

  } catch (error) {
    console.error("Error:", error);
    alert("Backend error. Check FastAPI terminal.");
  }

  resetAnalyzeButton();
});

function resetAnalyzeButton() {
  analyzeBtn.textContent = "Analyze Conversation";
  analyzeBtn.disabled = false;
}

// ------------------------------
// Update Agent Output
// ------------------------------
function updateAgentOutput(result) {
  document.getElementById("currentStage").textContent =
    result.active_stage || "Unknown";

  const confidence = result.stage_detection?.confidence || 0;

  document.getElementById("confidenceScore").textContent =
    Math.round(confidence * 100) + "%";

  document.getElementById("stageCompleted").textContent = result.stage_completed
    ? "Yes"
    : "No";

  const checklistStatus = result.checklist?.status || "";
  const checklistIsInactive = ["NA", "not_configured"].includes(checklistStatus);
  const progress = result.checklist?.completion_percent || 0;

  document.getElementById("checklistProgress").textContent = checklistIsInactive
    ? formatText(checklistStatus || "NA")
    : progress + "%";

  document.getElementById("progressFill").style.width = checklistIsInactive ? "0%" : progress + "%";

  document.getElementById("nextQuestion").textContent =
    result.next_best_question || result.next_question || "No question generated.";
}

// ------------------------------
// Update Checklist
// ------------------------------
function updateChecklist(result) {
  const coveredItems = result.checklist?.covered_items || [];
  const missingItems = result.checklist?.missing_items || [];
  const status = result.checklist?.status || "";

  if (["NA", "not_configured"].includes(status)) {
    const label = status === "not_configured" ? "Checklist not configured" : "Checklist NA";
    updateList("coveredItems", [label]);
    updateList("missingItems", [label]);
    return;
  }

  updateList("coveredItems", coveredItems);
  updateList("missingItems", missingItems);
}

function updateList(elementId, items) {
  const list = document.getElementById(elementId);
  list.innerHTML = "";

  if (!items || items.length === 0) {
    const li = document.createElement("li");
    li.textContent = "None";
    list.appendChild(li);
    return;
  }

  items.forEach((item) => {
    const li = document.createElement("li");
    li.textContent = formatText(item);
    list.appendChild(li);
  });
}

// ------------------------------
// Conversation History
// ------------------------------
function updateConversationHistory(conversationWindow) {
  const chatBox = document.getElementById("conversationHistory");
  chatBox.innerHTML = "";

  if (!conversationWindow || conversationWindow.length === 0) {
    chatBox.innerHTML = "<p>No conversation history yet.</p>";
    return;
  }

  conversationWindow.forEach((msg) => {
    const div = document.createElement("div");

    const speakerClass = msg.speaker === "advisor" ? "advisor" : "customer";

    div.className = `bubble ${speakerClass}`;
    div.innerHTML = `<strong>${formatText(msg.speaker)}:</strong> ${msg.text}`;

    chatBox.appendChild(div);
  });
}

// ------------------------------
// Output Analysis
// ------------------------------
function updateOutputAnalysis(result) {
  const stageReason = result.stage_detection?.reason || "No reason available.";

  const checklistReason =
    result.checklist?.reason || "No checklist reason available.";

  const missingItems = result.checklist?.missing_items || [];

  const whyStage = document.getElementById("whyStage");
  const whyChecklist = document.getElementById("whyChecklist");
  const whatMissing = document.getElementById("whatMissing");
  const advisorAction = document.getElementById("advisorAction");

  if (whyStage) {
    whyStage.textContent = stageReason;
  }

  if (whyChecklist) {
    whyChecklist.textContent = checklistReason;
  }

  if (whatMissing) {
    const status = result.checklist?.status || "";
    if (["NA", "not_configured"].includes(status)) {
      whatMissing.textContent = status === "not_configured" ? "Checklist is not configured." : "Checklist is not active yet.";
    } else if (missingItems.length > 0) {
      whatMissing.textContent =
        "Things still to cover: " + missingItems.map(formatText).join(", ");
    } else {
      whatMissing.textContent = "No missing checklist items.";
    }
  }

  if (advisorAction) {
    advisorAction.textContent =
      result.call_driver_guidance ||
      result.next_best_question ||
      result.next_question ||
      "Continue the conversation naturally.";
  }
}

// ------------------------------
// Summary
// ------------------------------
function updateSummary(result) {
  const summaryIntent = document.getElementById("summaryIntent");
  const summaryConcern = document.getElementById("summaryConcern");
  const summaryNextStep = document.getElementById("summaryNextStep");

  if (summaryIntent) {
    summaryIntent.textContent = `Current conversation is in ${result.active_stage || "Unknown"} stage.`;
  }

  if (summaryConcern) {
    const missingItems = result.checklist?.missing_items || [];
    const status = result.checklist?.status || "";

    summaryConcern.textContent =
      ["NA", "not_configured"].includes(status)
        ? (status === "not_configured" ? "Checklist is not configured." : "Checklist is not active yet.")
        : missingItems.length > 0
        ? missingItems.map(formatText).join(", ")
        : "No major missing context.";
  }

  if (summaryNextStep) {
    summaryNextStep.textContent =
      result.next_best_question || result.next_question || "Continue conversation.";
  }
}

function normalizeResult(result) {
  const action = result?.action_result || result || {};
  const metadata = action.metadata || result.metadata || {};
  const summary = action.summary_result || result.summary_result || {};
  const checklist = metadata.checklist || result.checklist || {};
  const stageDetection = metadata.stage_detection || result.stage_detection || {};
  const assistEvents = action.assist_events || result.assist_events || [];

  return {
    raw: result,
    answer: action.answer || result.answer || "",
    status: action.status || result.status || "",
    call_purpose: metadata.call_purpose || "NA",
    purpose_status: metadata.purpose_status || "not_started",
    active_stage: metadata.active_stage || result.active_stage || "NA",
    stage_status: metadata.stage_status || "not_started",
    stage_detection: stageDetection,
    stage_completed: checklist.status && ["NA", "not_configured"].includes(checklist.status)
      ? false
      : Number(checklist.completion_percent || 0) >= 95,
    checklist,
    next_best_question:
      metadata.next_question ||
      result.next_best_question ||
      checklist.next_best_question ||
      "",
    next_question: metadata.next_question || "",
    call_driver_guidance: metadata.call_driver_guidance || "",
    current_topic: metadata.current_topic || "NA",
    topic_status: metadata.topic_status || "not_started",
    topic_changed: Boolean(metadata.topic_changed),
    intelligence_status: metadata.intelligence_status || "not_started",
    intelligence_events: metadata.intelligence_events || [],
    covered_topics: metadata.covered_topics || [],
    must_cover_items: metadata.must_cover_items || [],
    assist_events: assistEvents,
    retrieval: {
      route: metadata.route || "",
      failed_node: metadata.failed_node || "",
      error_type: metadata.error_type || "",
      error_message: metadata.error_message || metadata.error || "",
      enriched_query: metadata.enriched_query || "",
      rag_chunks: metadata.rag_top_chunks || [],
      rag_sources: metadata.rag_sources || [],
      rag_ms: metadata.rag_retrieve_duration_ms || 0,
      web_results: metadata.web_top_results || [],
      web_ms: metadata.web_search_duration_ms || 0,
      generation_ms: metadata.generation_duration_ms || 0,
    },
    conversation_window:
      metadata.last_5_turns ||
      result.conversation_window ||
      [],
    summary_result: summary,
  };
}

function updateAssistEvents(result) {
  const container = document.getElementById("assistEvents");
  if (!container) return;
  container.innerHTML = "";

  const events = result.assist_events || [];
  if (result.answer && !events.some((event) => event.type === "answer")) {
    events.unshift({
      type: "answer",
      text: result.answer,
      confidence: 0,
      reason: "Answer returned by Live Assist.",
    });
  }

  if (!events.length) {
    container.innerHTML = "<p class='helper'>No assist events yet.</p>";
    return;
  }

  events.forEach((event) => {
    const div = document.createElement("div");
    div.className = "event-item";
    div.innerHTML = `
      <strong>${formatText(event.type || "event")}</strong>
      <p>${event.text || event.reason || "No visible text."}</p>
      <small>${event.reason || ""}</small>
    `;
    container.appendChild(div);
  });
}

function updateRetrievalMeta(result) {
  const container = document.getElementById("retrievalMeta");
  if (!container) return;
  const retrieval = result.retrieval || {};
  const ragSources = uniqueValues(
    (retrieval.rag_sources || retrieval.rag_chunks || [])
      .map((chunk) =>
        typeof chunk === "object"
          ? chunk.source_filename || chunk.filename || chunk.source || ""
          : chunk
      )
      .filter((value) =>
        typeof value === "string" &&
        value.trim() &&
        (value.endsWith(".pdf") || value.endsWith(".txt") || value.endsWith(".docx")),
      ),
  );
  const fallbackSources = uniqueValues(
    (retrieval.rag_chunks || [])
      .map((chunk) =>
        typeof chunk === "object"
          ? chunk.source_filename || chunk.filename || chunk.source || ""
          : "",
      )
      .filter(Boolean),
  );
  const sourceText = ragSources.length ? ragSources.join(", ") : fallbackSources.join(", ");
  const cells = [
    ["Route", retrieval.route || result.status || "-"],
    ["Failed node", retrieval.failed_node || "-"],
    ["Error", retrieval.error_type || "-"],
    ["RAG chunks", String((retrieval.rag_chunks || []).length)],
    ["RAG time", `${Math.round(retrieval.rag_ms || 0)} ms`],
    ["Web results", String((retrieval.web_results || []).length)],
    ["Web time", `${Math.round(retrieval.web_ms || 0)} ms`],
    ["Generation time", `${Math.round(retrieval.generation_ms || 0)} ms`],
    ["RAG sources", sourceText || "-"],
  ];
  container.innerHTML = cells
    .map(
      ([label, value]) => `
        <div class="meta-cell">
          <p>${label}</p>
          <strong>${value}</strong>
        </div>
      `,
    )
    .join("");

  if (retrieval.error_message) {
    const error = document.createElement("div");
    error.className = "meta-cell meta-error";
    error.innerHTML = `
      <p>Error detail</p>
      <strong>${escapeHTML(retrieval.error_message)}</strong>
    `;
    container.appendChild(error);
  }
}

// ------------------------------
// New Analysis / Reset
// ------------------------------
newAnalysisBtn.addEventListener("click", async () => {
  transcriptInput.value = "";
  fileInput.value = "";
  selectedFile = null;
  fileName.textContent = "No file selected";
  results.classList.add("hidden");
  renderTurnByTurnAnalysis([]);

  try {
    await fetch("/reset", {
      method: "POST",
    });
  } catch (error) {
    console.error("Reset error:", error);
  }

  window.scrollTo({
    top: 0,
    behavior: "smooth",
  });
});

if (refreshPlaybookBtn) {
  refreshPlaybookBtn.addEventListener("click", loadPlaybookSuggestions);
}

if (refreshDocumentsBtn) {
  refreshDocumentsBtn.addEventListener("click", loadDocuments);
}

if (uploadKbBtn) {
  uploadKbBtn.addEventListener("click", uploadKnowledgeBase);
}

async function loadPlaybookSuggestions() {
  const container = document.getElementById("playbookSuggestions");
  if (!container) return;

  try {
    const response = await fetch("/playbooks/suggestions?status=pending");
    if (!response.ok) throw new Error("Failed to load suggestions");
    const data = await response.json();
    renderPlaybookSuggestions(data.suggestions || []);
  } catch (error) {
    console.error("Playbook suggestions error:", error);
    container.innerHTML = "<p class='helper'>Unable to load playbook suggestions.</p>";
  }
}

async function loadDocuments() {
  const container = document.getElementById("documentList");
  if (!container) return;

  try {
    const response = await fetch("/documents");
    if (!response.ok) throw new Error("Failed to load documents");
    const data = await response.json();
    renderDocuments(data.documents || []);
  } catch (error) {
    console.error("Documents error:", error);
    container.innerHTML = "<p class='helper'>Unable to load indexed documents.</p>";
  }
}

async function uploadKnowledgeBase() {
  if (!selectedKbFile) {
    alert("Please select a PDF first.");
    return;
  }

  uploadKbBtn.disabled = true;
  uploadKbBtn.textContent = "Uploading...";
  kbUploadStatus.textContent = "Uploading and indexing knowledge-base PDF...";

  try {
    const formData = new FormData();
    formData.append("file", selectedKbFile);
    const response = await fetch("/documents/upload", {
      method: "POST",
      body: formData,
    });
    if (!response.ok) throw new Error("PDF upload failed");
    const data = await response.json();
    kbUploadStatus.textContent = `Upload queued. Job ${data.job_id}. Indexing is running in background.`;
    if (data.job_id) {
      pollDocumentJob(data.job_id);
    }
    loadDocuments();
  } catch (error) {
    console.error("KB upload error:", error);
    kbUploadStatus.textContent = "Knowledge-base upload failed. Check backend logs.";
  }

  uploadKbBtn.disabled = false;
  uploadKbBtn.textContent = "Upload Knowledge Base";
}

async function pollDocumentJob(jobId) {
  const started = Date.now();
  while (Date.now() - started < 120000) {
    try {
      const response = await fetch(`/documents/jobs/${jobId}`);
      if (!response.ok) throw new Error("Job status failed");
      const data = await response.json();
      kbUploadStatus.textContent = `KB job ${jobId}: ${data.status}`;
      if (data.status === "ok" || data.status === "error" || data.status === "ready") {
        kbUploadStatus.textContent =
          data.status === "ok"
            ? `Knowledge base indexed. Chunks: ${data.chunk_count || 0}`
            : `Knowledge-base job ended with status: ${data.status}${data.error ? ` (${data.error})` : ""}`;
        loadDocuments();
        return;
      }
    } catch (error) {
      console.error("Job polling error:", error);
      kbUploadStatus.textContent = `Unable to poll KB job ${jobId}.`;
      return;
    }
    await new Promise((resolve) => setTimeout(resolve, 3000));
  }
  kbUploadStatus.textContent = `KB job still running. Refresh document list to check status.`;
}

function renderDocuments(documents) {
  const container = document.getElementById("documentList");
  if (!container) return;
  container.innerHTML = "";

  if (!documents.length) {
    container.innerHTML = "<p class='helper'>No indexed knowledge-base PDFs yet.</p>";
    return;
  }

  documents.forEach((doc) => {
    const div = document.createElement("div");
    div.className = "suggestion-item";
    div.innerHTML = `
      <strong>${escapeHTML(doc.filename || "document.pdf")}</strong>
      <p>Status: ${escapeHTML(doc.status || "-")}</p>
      <small>Chunks: ${doc.chunk_count || 0} | Tokens: ${doc.total_tokens || 0}</small>
    `;
    container.appendChild(div);
  });
}

function renderPlaybookSuggestions(suggestions) {
  const container = document.getElementById("playbookSuggestions");
  if (!container) return;
  container.innerHTML = "";

  if (!suggestions.length) {
    container.innerHTML = "<p class='helper'>No pending suggestions.</p>";
    return;
  }

  suggestions.forEach((item) => {
    const suggestion = item.suggestion || {};
    const div = document.createElement("div");
    div.className = "suggestion-item";
    div.innerHTML = `
      <strong>Session ${item.session_id || "-"}</strong>
      <p>Observed stage: ${suggestion.observed_stage || "-"}</p>
      <small>Topics: ${(suggestion.covered_topics || []).join(", ") || "-"}</small>
      <div class="suggestion-actions">
        <button type="button" data-action="approve" data-id="${item.id}">Approve</button>
        <button type="button" data-action="reject" data-id="${item.id}">Reject</button>
      </div>
    `;
    container.appendChild(div);
  });

  container.querySelectorAll("button[data-action]").forEach((button) => {
    button.addEventListener("click", async () => {
      const action = button.dataset.action;
      const id = button.dataset.id;
      await fetch(`/playbooks/suggestions/${id}/${action}`, { method: "POST" });
      loadPlaybookSuggestions();
    });
  });
}

function renderTurnByTurnAnalysis(turnResults) {
  const section = document.getElementById("turnByTurnSection");
  const container = document.getElementById("turnByTurnAnalysis");
  if (!section || !container) return;

  container.innerHTML = "";
  if (!turnResults || !turnResults.length) {
    section.classList.add("hidden");
    return;
  }

  section.classList.remove("hidden");
  turnResults.forEach((turn) => {
    const normalized = normalizeResult(turn.result);
    const trace = turn.turn_trace || buildTurnTraceFromResult(turn, normalized);
    const roleClass = (trace.resolved_role || turn.speaker) === "customer" ? "customer" : "advisor";
    const confidence = Math.round(Number(trace.stage_agent_output?.confidence || 0) * 100);
    const stageChangeText = trace.stage_changed
      ? `Changed from ${trace.previous_stage || "Unknown"}`
      : "No stage change";
    const events = trace.assist_events || [];

    const div = document.createElement("div");
    div.className = `turn-card ${roleClass}`;
    div.innerHTML = `
      <div class="turn-card-header">
        <div>
          <strong>Turn ${trace.turn_number || turn.turn_number} - ${formatText(trace.resolved_role || turn.speaker)}</strong>
          <p>${escapeHTML(trace.raw_speaker || turn.raw_speaker || "")}</p>
        </div>
        <span>${escapeHTML(stageChangeText)}</span>
      </div>
      <p class="turn-transcript">${escapeHTML(trace.transcript || turn.transcript || "")}</p>
      ${turn.result?.translated_utterance ? `<p class="turn-translation"><strong>English translation:</strong> ${escapeHTML(turn.result.translated_utterance)}</p>` : ""}
      <div class="turn-meta-grid">
        <div>
          <p>Active Stage</p>
          <strong>${escapeHTML(trace.active_stage || normalized.active_stage || "-")}</strong>
        </div>
        <div>
          <p>Active Topic</p>
          <strong>${escapeHTML(trace.active_topic || normalized.current_topic || "-")}</strong>
        </div>
        <div>
          <p>Stage Confidence</p>
          <strong>${confidence}%</strong>
        </div>
        <div>
          <p>Topic Changed</p>
          <strong>${trace.topic_changed ? "Yes" : "No"}</strong>
        </div>
      </div>
      <div class="turn-output-grid">
        <div>
          <h3>Stage Agent Output</h3>
          <p>${escapeHTML(trace.stage_agent_output?.reason || "No stage reason returned.")}</p>
        </div>
        <div>
          <h3>Question Agent Output</h3>
          <p>${escapeHTML(trace.question_agent_output || "No next question generated.")}</p>
        </div>
        <div>
          <h3>Call Driver Output</h3>
          <p>${escapeHTML(trace.call_driver_output || "No call-driver guidance generated.")}</p>
        </div>
        <div>
          <h3>Assist Events</h3>
          <p>${escapeHTML(formatEventSummary(events))}</p>
        </div>
      </div>
    `;
    container.appendChild(div);
  });
}

function buildTurnTraceFromResult(turn, normalized) {
  const metadata = turn.result?.action_result?.metadata || {};
  const stageDetection = metadata.stage_detection || {};
  return {
    turn_number: turn.turn_number,
    raw_speaker: turn.raw_speaker,
    resolved_role: turn.resolved_role || turn.speaker,
    workflow_speaker: turn.workflow_speaker,
    transcript: turn.transcript,
    active_stage: metadata.active_stage || normalized.active_stage || "-",
    previous_stage: metadata.previous_stage || "",
    stage_changed: Boolean(stageDetection.stage_changed),
    active_topic: metadata.current_topic || "",
    topic_changed: Boolean(metadata.topic_changed),
    stage_agent_output: {
      confidence: stageDetection.confidence || metadata.stage_confidence || 0,
      reason: stageDetection.reason || "",
    },
    question_agent_output: metadata.next_question || "",
    call_driver_output: metadata.call_driver_guidance || "",
    assist_events: turn.result?.action_result?.assist_events || [],
  };
}

function formatEventSummary(events) {
  if (!events || !events.length) return "No assist events on this turn.";
  return events
    .map((event) => {
      const type = formatText(event.type || "event");
      const text = event.text || event.reason || "";
      return `${type}: ${text}`;
    })
    .join(" | ");
}

function uniqueValues(values) {
  return [...new Set(values)];
}

// ------------------------------
// Helpers
// ------------------------------
function escapeHTML(value) {
  return (value || "")
    .toString()
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function formatText(text) {
  if (!text) return "";

  return text
    .toString()
    .replaceAll("_", " ")
    .replace(/\b\w/g, (char) => char.toUpperCase());
}

function formatSpeakerValue(speaker) {
  if (!speaker) return "Customer";

  const lower = speaker.toLowerCase();

  if (lower === "advisor") return "Advisor";
  if (lower === "customer") return "Customer";

  return "Customer";
}


function updateUploadedTurnHistory(turnResults) {
  const chatBox = document.getElementById("conversationHistory");
  chatBox.innerHTML = "";

  if (!turnResults || turnResults.length === 0) {
    chatBox.innerHTML = "<p>No conversation history yet.</p>";
    return;
  }

  turnResults.forEach((turn) => {
    const normalized = normalizeResult(turn.result);
    const div = document.createElement("div");

    const speakerClass =
      (turn.resolved_role || turn.speaker) === "advisor" ? "advisor" : "customer";

    div.className = `bubble ${speakerClass}`;
    div.innerHTML = `
      <strong>Turn ${turn.turn_number} - ${formatText(turn.resolved_role || turn.speaker)}:</strong>
      ${escapeHTML(turn.transcript)}
      ${turn.result?.translated_utterance ? `<br><small>English translation: ${escapeHTML(turn.result.translated_utterance)}</small>` : ""}
      <br>
      <small>Stage: ${escapeHTML(normalized.active_stage)}</small>
    `;

    chatBox.appendChild(div);
  });
}

loadDocuments();
