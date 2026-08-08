"""Generates the Business & Technical Requirements Document (BRD/TRD) as a .docx.

Usage: python tools/generate_requirements_doc.py [output.docx]
Source inputs: highlevel_BRD.docx, technical-spec.md, curriculum.json, candidates.json
"""

import json
import sys

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

ACCENT = RGBColor(0x1F, 0x3B, 0x73)
DEFAULT_OUTPUT = "AI_Interview_Agent_Business_and_Technical_Requirements.docx"


def set_base_styles(doc):
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(10.5)
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.12
    for name, size, color in (
        ("Title", 26, ACCENT),
        ("Heading 1", 16, ACCENT),
        ("Heading 2", 13, ACCENT),
        ("Heading 3", 11.5, ACCENT),
    ):
        style = doc.styles[name]
        style.font.name = "Calibri"
        style.font.size = Pt(size)
        style.font.color.rgb = color
        style.font.bold = True


def add_field(paragraph, instruction):
    run = paragraph.add_run()
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = instruction
    separate = OxmlElement("w:fldChar")
    separate.set(qn("w:fldCharType"), "separate")
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    for element in (begin, instr, separate, end):
        run._r.append(element)


def add_footer_page_numbers(doc):
    footer = doc.sections[0].footer
    paragraph = footer.paragraphs[0]
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.add_run("AI Interview Agent — Business & Technical Requirements  |  Page ")
    add_field(paragraph, "PAGE")
    paragraph.add_run(" of ")
    add_field(paragraph, "NUMPAGES")
    for run in paragraph.runs:
        run.font.size = Pt(8)
        run.font.color.rgb = RGBColor(0x66, 0x66, 0x66)


def h(doc, text, level):
    return doc.add_heading(text, level=level)


def para(doc, text, bold=False, italic=False):
    p = doc.add_paragraph()
    run = p.add_run(text)
    run.bold = bold
    run.italic = italic
    return p


def bullets(doc, items, style="List Bullet"):
    for item in items:
        p = doc.add_paragraph(style=style)
        if isinstance(item, tuple):
            lead, rest = item
            p.add_run(lead).bold = True
            p.add_run(rest)
        else:
            p.add_run(item)


def table(doc, headers, rows, widths=None):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Light Grid Accent 1"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, name in enumerate(headers):
        cell = t.rows[0].cells[i]
        cell.text = ""
        run = cell.paragraphs[0].add_run(name)
        run.bold = True
    for row in rows:
        cells = t.add_row().cells
        for i, value in enumerate(row):
            cells[i].text = ""
            cells[i].paragraphs[0].add_run(str(value))
    if widths:
        for row in t.rows:
            for i, width in enumerate(widths):
                row.cells[i].width = Inches(width)
    for row in t.rows:
        for cell in row.cells:
            for p in cell.paragraphs:
                p.paragraph_format.space_after = Pt(2)
                for run in p.runs:
                    run.font.size = Pt(9.5)
    doc.add_paragraph()
    return t


def cover(doc):
    doc.add_paragraph()
    title = doc.add_paragraph("AI Interview Agent", style="Title")
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sub = para(doc, "Business & Technical Requirements Document", bold=True)
    sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sub.runs[0].font.size = Pt(15)
    tag = para(doc, "“Build the interviewer, not the interview.”", italic=True)
    tag.alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.add_paragraph()
    table(
        doc,
        ["Field", "Value"],
        [
            ("Document title", "AI Interview Agent — Business & Technical Requirements"),
            ("Version", "1.0 (Draft for review)"),
            ("Status", "For review"),
            ("Repository", "radhikasinghal-collab/AI_Interview_Agent"),
            ("Derived from", "highlevel_BRD.docx, technical-spec.md, curriculum.json, candidates.json"),
            ("Audience", "Product, engineering, cohort operations, hackathon evaluators"),
            ("Owner", "AI Cohort program team"),
        ],
        widths=[1.7, 4.6],
    )
    para(
        doc,
        "This document expands the high-level BRD into an implementable specification. Business "
        "sections (1–6) define why the agent exists and how success is judged; technical sections "
        "(7–15) define the architecture, API contract, data contracts, agent logic, and delivery plan.",
        italic=True,
    )
    doc.add_page_break()


def toc(doc):
    h(doc, "Table of Contents", 1)
    p = doc.add_paragraph()
    add_field(p, r'TOC \o "1-2" \h \z \u')
    para(
        doc,
        "(In Microsoft Word, right-click the table of contents and choose “Update Field” to populate page numbers.)",
        italic=True,
    )
    doc.add_page_break()


def part_business(doc, curriculum, candidates):
    h(doc, "1. Executive Summary", 1)
    para(
        doc,
        "The AI Cohort is a 31-day enterprise AI engineering program spanning 8 modules and covering "
        "retrieval-augmented generation, vector databases, prompt engineering and fine-tuning, agentic AI, "
        "the Model Context Protocol, evaluation and security, and production deployment. Learners finish the "
        "programme able to build these systems, but they are frequently unable to articulate the systems and "
        "the engineering trade-offs behind them under interview conditions.",
    )
    para(
        doc,
        "The AI Interview Agent closes that gap. It is a conversational agent that conducts a realistic, "
        "multi-turn technical interview personalised to an individual learner's journey through the cohort: "
        "what they completed, what they struggled with, and what they skipped. It adapts as the conversation "
        "progresses, asks intelligent follow-ups, holds context across the session, and ends with structured, "
        "actionable feedback. The deliverable is a single HTTP endpoint (POST /api/interview) plus whatever "
        "frontend, model, and orchestration the team chooses.",
    )

    h(doc, "2. Business Context & Problem Statement", 1)
    h(doc, "2.1 Current situation", 2)
    bullets(
        doc,
        [
            "Cohort learners complete daily missions with per-day objectives and tooling, producing a rich but unused signal of individual strengths and weaknesses.",
            "Interview preparation today is generic: static question banks that ignore what the learner actually built or skipped.",
            "Human mock interviews scale poorly — they require a senior engineer per learner per session and are inconsistent between interviewers.",
            "Learners receive no structured, comparable read-out of readiness after practice.",
        ],
    )
    h(doc, "2.2 Problem statement", 2)
    para(
        doc,
        "Cohort graduates lack a scalable, personalised way to rehearse and evidence technical communication. "
        "Consequently, interview readiness is unmeasured, coaching effort is unfocused, and demonstrable programme "
        "outcomes are weaker than the underlying skill level warrants.",
    )
    h(doc, "2.3 Opportunity", 2)
    para(
        doc,
        "Curriculum data and per-candidate progress signals already exist in structured form. Combining them with an "
        "LLM-driven interviewer produces an on-demand, consistent, curriculum-grounded interviewer that can be run "
        "repeatedly at negligible marginal cost, and that emits comparable feedback for every learner.",
    )

    h(doc, "3. Goals, Objectives & Success Metrics", 1)
    h(doc, "3.1 Business objectives", 2)
    table(
        doc,
        ["ID", "Objective", "Rationale"],
        [
            ("BO-1", "Provide every learner an on-demand personalised mock technical interview", "Removes the senior-engineer bottleneck"),
            ("BO-2", "Ground every question in the learner's own curriculum history", "Interview must feel earned, not generic"),
            ("BO-3", "Emit structured feedback (summary, strengths, gaps, next steps)", "Turns practice into an actionable plan"),
            ("BO-4", "Make readiness measurable and comparable across the cohort", "Enables coaching prioritisation and programme reporting"),
            ("BO-5", "Deliver a conversation that feels like a real interview, not a questionnaire", "Realism is the core value proposition"),
        ],
        widths=[0.6, 2.9, 2.8],
    )
    h(doc, "3.2 Success metrics", 2)
    table(
        doc,
        ["Metric", "Definition", "Target"],
        [
            ("Coverage compliance", "Sessions asking ≥ 8 questions across ≥ 4 distinct curriculum days", "100% of completed sessions"),
            ("Personalisation rate", "Questions traceable to a specific day/objective in the candidate's history", "≥ 90%"),
            ("Follow-up depth", "Questions that demonstrably build on the previous answer", "≥ 40% of questions"),
            ("Feedback completeness", "Final payload with non-empty summary, strengths, gaps, next", "100% of completed sessions"),
            ("Realism rating", "Learner-rated “felt like a real interview” (1–5)", "≥ 4.0 mean"),
            ("Turn latency", "P95 time from candidate message to agent reply", "≤ 5 s"),
            ("Session completion", "Sessions started that reach done = true", "≥ 85%"),
        ],
        widths=[1.5, 3.2, 1.6],
    )

    h(doc, "4. Stakeholders & Personas", 1)
    table(
        doc,
        ["Stakeholder / persona", "Interest", "Key needs"],
        [
            ("Cohort learner (primary user)", "Interview readiness", "Realistic, fair interview on topics they studied; concrete next steps"),
            ("Cohort instructor / mentor", "Learner outcomes", "Visibility into cohort-wide gaps to target teaching"),
            ("Programme operations", "Scale and cost", "No per-session human effort; reliable service"),
            ("Hiring manager (downstream)", "Signal quality", "Feedback that reflects genuine capability"),
            ("Hackathon evaluator", "Compliance and craft", "Endpoint conforms to spec; interview quality and UX are evident"),
            ("Engineering team", "Buildability", "Unambiguous API contract, data contracts, and acceptance criteria"),
        ],
        widths=[1.9, 1.5, 2.9],
    )

    h(doc, "5. Scope", 1)
    h(doc, "5.1 In scope", 2)
    bullets(
        doc,
        [
            "A conversational, multi-turn technical interview driven by an AI agent.",
            "Personalisation from the supplied curriculum and candidate-profile data.",
            "Adaptive questioning: follow-ups derived from the candidate's previous answers.",
            "Session-scoped conversation state keyed by sessionId.",
            "Structured end-of-interview feedback: summary, strengths, gaps, next.",
            "A single unauthenticated HTTP endpoint, POST /api/interview, per the technical specification.",
            "Optional frontend to exercise the interview (free choice of technology).",
        ],
    )
    h(doc, "5.2 Out of scope", 2)
    bullets(
        doc,
        [
            "Voice interaction (speech-to-text / text-to-speech).",
            "User authentication or authorisation.",
            "Persistent user accounts and profile management.",
            "Long-term conversation history across sessions.",
            "Native mobile applications.",
        ],
    )
    h(doc, "5.3 Assumptions", 2)
    bullets(
        doc,
        [
            "Curriculum and candidate data are synthetic, supplied as static JSON, and safe to embed in prompts.",
            "The client supplies the candidate object on the first request; the service does not look candidates up.",
            "One interview equals one sessionId; concurrent sessions are independent.",
            "An LLM endpoint (hosted or local) is reachable from the runtime environment.",
        ],
    )
    h(doc, "5.4 Constraints", 2)
    bullets(
        doc,
        [
            "The API contract in technical-spec.md is fixed; response field names and types may not change.",
            "Minimum of 8 questions across at least 4 distinct curriculum days per interview.",
            "No authentication may be required on the endpoint.",
            "Model, framework, retrieval strategy, and architecture are otherwise unconstrained.",
        ],
    )

    h(doc, "6. Business Requirements", 1)
    para(doc, "Priority uses MoSCoW: M = Must, S = Should, C = Could.")
    table(
        doc,
        ["ID", "Requirement", "Priority", "Acceptance criteria"],
        [
            ("BR-1", "Conduct a conversational technical interview over multiple turns", "M", "A session sustains ≥ 8 agent questions with coherent turn-taking"),
            ("BR-2", "Ask ≥ 8 questions spanning ≥ 4 distinct curriculum days", "M", "Session transcript maps questions to ≥ 4 distinct day numbers"),
            ("BR-3", "Generate follow-up questions from prior responses", "M", "At least one follow-up explicitly references content of the previous answer"),
            ("BR-4", "Maintain conversation context for the whole interview", "M", "The agent never repeats a question and can reference earlier answers"),
            ("BR-5", "Personalise question selection to the candidate profile", "M", "Questions target completed/high-attempt days; skipped days are not assessed as knowledge"),
            ("BR-6", "Produce structured feedback at the end", "M", "Final response has done = true and a feedback object with all four fields populated"),
            ("BR-7", "Expose POST /api/interview exactly as specified", "M", "Contract tests for start, turn, and end all pass"),
            ("BR-8", "Adapt difficulty to seniority and demonstrated depth", "S", "Question depth differs measurably between a 9-year senior and a junior profile"),
            ("BR-9", "Probe topics with high attempt counts more deeply", "S", "Days with attempts ≥ 3 receive at least one targeted question"),
            ("BR-10", "Close the interview gracefully with a summary turn", "S", "The final reply signals completion in natural language"),
            ("BR-11", "Provide a demo frontend for the interview", "C", "A UI can complete a full interview end to end"),
            ("BR-12", "Expose per-question scoring alongside narrative feedback", "C", "Feedback includes per-topic ratings without breaking the contract"),
        ],
        widths=[0.55, 2.3, 0.6, 2.85],
    )

    h(doc, "6.1 Provided business inputs", 2)
    modules = curriculum.get("modules", [])
    days = curriculum.get("days", [])
    cands = candidates.get("candidates", [])
    para(
        doc,
        f"Cohort: {curriculum.get('cohort', 'AI Cohort')} — {len(modules)} modules, {len(days)} day entries, "
        f"{len(cands)} candidate profiles supplied.",
    )
    table(
        doc,
        ["Module", "Title", "Days"],
        [(m.get("n"), m.get("title"), "–".join(str(d) for d in m.get("days", []))) for m in modules],
        widths=[0.8, 4.0, 1.2],
    )


def part_technical(doc, curriculum, candidates):
    doc.add_page_break()
    h(doc, "7. Solution Overview", 1)
    para(
        doc,
        "The service is a stateful-per-session HTTP API in front of an interviewer agent. On the first call it "
        "builds an interview plan from the candidate profile and the curriculum; on each subsequent call it "
        "evaluates the answer, decides whether to drill down or move on, and either asks the next question or "
        "closes the interview with structured feedback.",
    )
    h(doc, "7.1 Logical components", 2)
    table(
        doc,
        ["Component", "Responsibility"],
        [
            ("API layer", "Validates requests, resolves sessionId, returns the reply/done/feedback contract"),
            ("Session store", "Holds per-session transcript, plan, coverage counters and phase"),
            ("Curriculum index", "Provides day titles, objectives and tools; optionally embedded for semantic retrieval"),
            ("Candidate analyser", "Derives strengths, struggle areas and skipped topics from missions and signals"),
            ("Interview planner", "Selects target days and question ladder satisfying the ≥ 8 questions / ≥ 4 days rule"),
            ("Interviewer agent", "Generates the next question or follow-up from transcript plus retrieved context"),
            ("Answer evaluator", "Rates each answer (depth, correctness, specificity) to drive adaptation"),
            ("Feedback generator", "Produces summary, strengths, gaps and next steps at completion"),
        ],
        widths=[1.7, 4.6],
    )
    h(doc, "7.2 Request flow", 2)
    bullets(
        doc,
        [
            "Client POSTs sessionId + candidate → API creates session, analyser + planner build the plan, agent returns the opening reply with done = false.",
            "Client POSTs sessionId + message → evaluator scores the answer, planner updates coverage, agent returns the next question or follow-up with done = false.",
            "When coverage and depth thresholds are met → feedback generator runs and the API returns done = true with the feedback object.",
        ],
        style="List Number",
    )

    h(doc, "8. API Requirements", 1)
    para(
        doc,
        "The contract below is normative and taken from technical-spec.md. A single endpoint, POST /api/interview, "
        "with no authentication; interview state is keyed by sessionId.",
    )
    h(doc, "8.1 Request", 2)
    table(
        doc,
        ["Field", "Type", "When", "Notes"],
        [
            ("sessionId", "string", "Always", "Client-generated identifier; identical for every turn of one interview"),
            ("candidate", "object", "First request only", "Candidate profile object matching the supplied schema"),
            ("message", "string", "Subsequent requests", "The candidate's latest answer"),
        ],
        widths=[1.1, 0.8, 1.4, 3.0],
    )
    h(doc, "8.2 Response", 2)
    table(
        doc,
        ["Field", "Type", "Required", "Notes"],
        [
            ("reply", "string", "Yes", "The interviewer's next utterance"),
            ("done", "boolean", "Yes", "false while the interview continues; true on the final turn"),
            ("feedback", "object", "Final turn only", "summary: string; strengths, gaps, next: string arrays of concise, actionable points"),
        ],
        widths=[1.0, 0.8, 0.9, 3.6],
    )
    h(doc, "8.3 Functional API requirements", 2)
    table(
        doc,
        ["ID", "Requirement"],
        [
            ("TR-API-1", "POST /api/interview accepts and returns application/json and requires no authentication"),
            ("TR-API-2", "A request carrying candidate and an unknown sessionId initialises a new session"),
            ("TR-API-3", "A request carrying message resumes the session identified by sessionId with full prior context"),
            ("TR-API-4", "Every non-final response returns reply with done = false and omits feedback"),
            ("TR-API-5", "The final response returns done = true and a feedback object with all four fields"),
            ("TR-API-6", "An unknown sessionId with no candidate returns HTTP 400 with a machine-readable error"),
            ("TR-API-7", "A message received after done = true is rejected or returns the terminal state idempotently"),
            ("TR-API-8", "Malformed JSON or a schema violation returns HTTP 400 without mutating session state"),
            ("TR-API-9", "Concurrent sessions are fully isolated; no cross-session context leakage"),
            ("TR-API-10", "An upstream model failure returns HTTP 502/503 and preserves the session for retry"),
        ],
        widths=[1.0, 5.3],
    )

    h(doc, "9. Data Requirements", 1)
    h(doc, "9.1 Curriculum (curriculum.json)", 2)
    days = curriculum.get("days", [])
    sample = days[20] if len(days) > 20 else (days[0] if days else {})
    table(
        doc,
        ["Field", "Type", "Description"],
        [
            ("cohort", "string", "Cohort label, e.g. programme length and module count"),
            ("modules[].n", "integer", "Module number"),
            ("modules[].title", "string", "Module title"),
            ("modules[].days", "integer[]", "Inclusive day range covered by the module"),
            ("days[].day", "integer", "Day number, 1–31"),
            ("days[].title", "string", "Day topic title"),
            ("days[].type", "string", "Day classification, e.g. SETUP, BUILD"),
            ("days[].tools", "string[]", "Tools and technologies used that day"),
            ("days[].objectives", "string[]", "Learning objectives — the primary source of question material"),
        ],
        widths=[1.5, 0.9, 3.9],
    )
    para(
        doc,
        f"Example day: day {sample.get('day')} — “{sample.get('title')}” "
        f"(type {sample.get('type')}; tools: {', '.join(sample.get('tools', []))}) with "
        f"{len(sample.get('objectives', []))} objectives.",
        italic=True,
    )
    h(doc, "9.2 Candidate profiles (candidates.json)", 2)
    table(
        doc,
        ["Field", "Type", "Description"],
        [
            ("member.id", "string", "Candidate identifier, e.g. CAND-001"),
            ("member.name", "string", "Display name used to address the candidate"),
            ("member.jobRole", "string", "Target or current role; drives question framing"),
            ("member.yearsExperience", "integer", "Seniority signal; drives difficulty calibration"),
            ("member.education", "string", "Educational background"),
            ("member.status", "string", "Progress status, e.g. COMPLETED, IN_PROGRESS"),
            ("missions[].day", "integer", "Curriculum day the mission belongs to"),
            ("missions[].title", "string", "Mission title"),
            ("missions[].passed", "boolean", "Whether the mission was passed"),
            ("missions[].attempts", "integer", "Attempt count; high values indicate struggle"),
            ("missions[].skipped", "boolean", "Present when the mission was skipped"),
            ("signals.commitDays", "integer", "Days with activity — consistency signal"),
            ("signals.missionsCompleted", "integer", "Total missions completed"),
            ("signals.missionsFirstTry", "integer", "Missions passed on the first attempt — fluency signal"),
        ],
        widths=[1.7, 0.9, 3.7],
    )
    h(doc, "9.3 Interpretation rules", 2)
    table(
        doc,
        ["Signal", "Interpretation", "Interview behaviour"],
        [
            ("passed = true, attempts = 1", "Confident mastery", "Ask depth/trade-off questions; probe design reasoning"),
            ("passed = true, attempts ≥ 3", "Fragile understanding", "Probe fundamentals of that day before advancing"),
            ("passed = false", "Unresolved gap", "Ask diagnostic questions; record in gaps"),
            ("skipped = true", "Never attempted", "Do not assess as knowledge; may surface in next steps"),
            ("missionsFirstTry / missionsCompleted high", "Strong fluency", "Raise overall difficulty"),
            ("low commitDays", "Fragmented engagement", "Favour breadth over deep specialisation"),
            ("high yearsExperience", "Senior candidate", "Emphasise architecture, trade-offs, production concerns"),
        ],
        widths=[1.7, 1.8, 2.8],
    )
    h(doc, "9.4 Session state", 2)
    bullets(
        doc,
        [
            ("sessionId — ", "primary key for all session state."),
            ("candidate — ", "profile snapshot captured on the first request."),
            ("plan — ", "target days, planned question ladder, and current position."),
            ("transcript — ", "ordered question/answer pairs with the day each question targets."),
            ("coverage — ", "question count and the set of distinct days already covered."),
            ("evaluations — ", "per-answer scores used for adaptation and final feedback."),
            ("phase — ", "warmup, core, deep-dive, or wrap-up."),
        ],
    )
    para(
        doc,
        "Session state is ephemeral and scoped to the interview; long-term history is explicitly out of scope. "
        "In-memory storage is acceptable for a single instance, but state must be externalised (e.g. Redis) if "
        "more than one instance serves traffic.",
    )

    h(doc, "10. Agent & Interview Logic Requirements", 1)
    table(
        doc,
        ["ID", "Requirement"],
        [
            ("TR-AG-1", "Derive an interview plan from the candidate profile before the first question is asked"),
            ("TR-AG-2", "Guarantee ≥ 8 questions across ≥ 4 distinct curriculum days by tracking coverage in session state"),
            ("TR-AG-3", "Ground every question in a specific day title, objective, or tool from the curriculum"),
            ("TR-AG-4", "Never assess a skipped mission as if it were studied"),
            ("TR-AG-5", "Evaluate each answer for correctness, depth and specificity and store the result"),
            ("TR-AG-6", "Ask a follow-up when an answer is vague, partially correct, or unusually strong"),
            ("TR-AG-7", "Advance to the next planned day when a topic is sufficiently explored"),
            ("TR-AG-8", "Calibrate difficulty from seniority, first-try ratio, and running evaluation scores"),
            ("TR-AG-9", "Ask exactly one question per turn and never repeat a question already asked"),
            ("TR-AG-10", "Handle non-answers (“I don't know”, off-topic, refusal) by simplifying or moving on gracefully"),
            ("TR-AG-11", "Progress through warmup, core, deep-dive and wrap-up phases"),
            ("TR-AG-12", "Produce feedback that cites concrete moments from the transcript rather than generic advice"),
            ("TR-AG-13", "Populate next with sequenced, curriculum-linked remediation steps"),
            ("TR-AG-14", "Keep replies conversational — no numbered scripts or multi-question dumps"),
            ("TR-AG-15", "Resist prompt injection from candidate messages; the interview objective cannot be overridden"),
        ],
        widths=[1.0, 5.3],
    )
    h(doc, "10.1 Question selection strategy (reference design)", 2)
    bullets(
        doc,
        [
            "Rank candidate days: passed-with-high-attempts first (fragile mastery), then confident days for depth, then failed days for diagnosis.",
            "Select at least four days spread across distinct modules to prove breadth.",
            "For each day, build a ladder: recall → application → trade-off/design → production concern.",
            "Interleave adaptive follow-ups from the previous answer between ladder steps.",
            "Stop when coverage thresholds are met and each target day has at least one evaluated answer.",
        ],
        style="List Number",
    )

    h(doc, "11. Non-Functional Requirements", 1)
    table(
        doc,
        ["Category", "Requirement", "Target"],
        [
            ("Performance", "Per-turn response latency", "P95 ≤ 5 s; ≤ 8 s hard ceiling"),
            ("Scalability", "Concurrent independent sessions on one instance", "≥ 25"),
            ("Reliability", "Endpoint availability during evaluation", "≥ 99% of requests non-5xx"),
            ("Resilience", "Model/network failure handling", "Retry with backoff, then 502/503 preserving session state"),
            ("Usability", "Interview realism and tone", "Conversational, one question per turn"),
            ("Observability", "Per-turn structured logs and metrics", "sessionId, turn index, target day, latency, token usage"),
            ("Maintainability", "Prompts and planning rules externalised from handler code", "Editable without touching the API layer"),
            ("Portability", "Runs locally and in a container with configuration via environment variables", "Single documented start command"),
            ("Cost", "Model spend per completed interview", "Bounded and measured; context trimming enabled"),
            ("Privacy & security", "Synthetic data only; no secrets in logs; input sanitisation", "No credential or PII leakage in logs or replies"),
        ],
        widths=[1.2, 3.1, 2.0],
    )

    h(doc, "12. Architecture & Technology Considerations", 1)
    para(
        doc,
        "Technology choice is deliberately open. The following options are recorded so a team can decide quickly "
        "and record the rationale; none is mandated by the brief.",
    )
    table(
        doc,
        ["Decision", "Options", "Considerations"],
        [
            ("Backend framework", "FastAPI (Python), Express/Nest (Node), Spring Boot (Java)", "FastAPI gives fast schema validation and matches the Python-centric curriculum"),
            ("LLM provider", "Hosted API model, or local model via Ollama", "Hosted favours quality; local favours cost, privacy and offline demos"),
            ("Orchestration", "Direct model calls with a state machine, or LangChain/LangGraph agents", "Explicit state machines are easier to make deterministic against the coverage rules"),
            ("Curriculum retrieval", "Direct JSON lookup by day, or embeddings + vector search", "31 days fit in context; retrieval adds value for objective-level grounding"),
            ("Session store", "In-process dictionary, or Redis", "Redis is required as soon as more than one instance runs"),
            ("Frontend", "None (API only), or a lightweight SPA chat UI", "A UI materially improves the demo and perceived realism"),
            ("Deployment", "Local process, Docker container, or managed container host", "Containerisation keeps the evaluation environment reproducible"),
        ],
        widths=[1.3, 2.3, 2.7],
    )

    h(doc, "13. Testing & Acceptance", 1)
    h(doc, "13.1 Test types", 2)
    bullets(
        doc,
        [
            ("Contract tests — ", "start, turn, and end payloads match the specified schemas exactly."),
            ("Coverage tests — ", "a scripted full interview yields ≥ 8 questions across ≥ 4 distinct days."),
            ("Adaptivity tests — ", "vague answers trigger follow-ups; strong answers escalate difficulty."),
            ("Personalisation tests — ", "high-attempt days are probed and skipped days are not assessed."),
            ("State tests — ", "interleaved sessions never leak context; unknown sessionId is rejected."),
            ("Robustness tests — ", "malformed JSON, empty message, post-completion message, upstream failure."),
            ("Persona regression — ", "several supplied profiles (senior completed, struggling, partially skipped) run end to end."),
        ],
    )
    h(doc, "13.2 Acceptance criteria", 2)
    table(
        doc,
        ["ID", "Acceptance criterion"],
        [
            ("AC-1", "POST /api/interview is reachable without authentication and honours the documented contract"),
            ("AC-2", "A full interview completes with ≥ 8 questions covering ≥ 4 distinct curriculum days"),
            ("AC-3", "At least one demonstrable follow-up references the candidate's previous answer"),
            ("AC-4", "The agent never repeats a question and correctly recalls earlier answers"),
            ("AC-5", "The final response returns done = true with summary, strengths, gaps and next all populated"),
            ("AC-6", "Question selection visibly reflects the candidate's mission history"),
            ("AC-7", "Error cases return appropriate 4xx/5xx responses without corrupting session state"),
            ("AC-8", "The service starts from documented instructions in a clean environment"),
        ],
        widths=[0.7, 5.6],
    )

    h(doc, "14. Delivery Plan", 1)
    para(
        doc,
        "Sequenced by dependency rather than calendar dates, so the plan holds for a hackathon sprint or a longer build.",
    )
    table(
        doc,
        ["Phase", "Deliverable", "Exit criterion"],
        [
            ("P0 — Skeleton", "Endpoint, request validation, in-memory session store", "Echo interview completes a start/turn/end cycle"),
            ("P1 — Grounding", "Curriculum index and candidate analyser", "Planner emits target days and a question ladder per profile"),
            ("P2 — Interviewer", "LLM question generation with transcript context", "Coherent multi-turn interview meeting coverage rules"),
            ("P3 — Adaptivity", "Answer evaluation and follow-up logic", "Vague and strong answers demonstrably change the next question"),
            ("P4 — Feedback", "Structured feedback generation", "Feedback cites transcript evidence and passes contract tests"),
            ("P5 — Hardening", "Error handling, logging, latency tuning, injection resistance", "All acceptance criteria pass"),
            ("P6 — Demo", "Optional chat UI, run/deploy instructions, walkthrough", "A reviewer completes an interview unaided"),
        ],
        widths=[1.2, 2.5, 2.6],
    )

    h(doc, "15. Risks, Dependencies & Open Questions", 1)
    h(doc, "15.1 Risks", 2)
    table(
        doc,
        ["ID", "Risk", "Impact", "Mitigation"],
        [
            ("R-1", "Model drifts off-curriculum and invents topics", "Feedback loses credibility", "Inject retrieved day objectives and constrain the question source"),
            ("R-2", "Coverage rule violated because the LLM controls flow", "Fails a hard requirement", "Enforce coverage in deterministic code, not in the prompt"),
            ("R-3", "Latency degrades the conversational feel", "Poor UX", "Trim context, stream or shorten replies, cache curriculum context"),
            ("R-4", "Context growth inflates cost and dilutes attention", "Cost and quality", "Summarise older turns and keep a compact running state"),
            ("R-5", "Prompt injection from candidate messages", "Interview subverted", "Treat messages as untrusted data; re-assert objectives per turn"),
            ("R-6", "In-memory state lost on restart or across instances", "Interviews break mid-session", "Externalise session state before horizontal scaling"),
            ("R-7", "Feedback is generic and unactionable", "Core value lost", "Require transcript citations and curriculum-linked next steps"),
            ("R-8", "Provider rate limits during evaluation", "Demo failure", "Retry with backoff plus a local-model fallback path"),
        ],
        widths=[0.5, 2.2, 1.1, 2.5],
    )
    h(doc, "15.2 Dependencies", 2)
    bullets(
        doc,
        [
            "Supplied curriculum.json and candidates.json remain the source of truth for grounding.",
            "technical-spec.md is the normative API contract.",
            "An available LLM inference endpoint (hosted or local) with sufficient quota.",
            "A runtime host reachable by evaluators for the demo.",
        ],
    )
    h(doc, "15.3 Open questions", 2)
    table(
        doc,
        ["ID", "Question", "Owner"],
        [
            ("Q-1", "Is there an upper bound on questions, or only the minimum of 8?", "Programme team"),
            ("Q-2", "Should the candidate be able to end the interview early, and what feedback is returned then?", "Product"),
            ("Q-3", "Are numeric per-topic scores wanted in addition to narrative feedback?", "Product"),
            ("Q-4", "Which LLM provider and model are approved for the demo environment?", "Engineering"),
            ("Q-5", "Should transcripts be retained for evaluation, given long-term history is out of scope?", "Programme team"),
            ("Q-6", "Is a frontend expected for judging, or is the API sufficient?", "Hackathon organisers"),
        ],
        widths=[0.5, 4.3, 1.5],
    )

    h(doc, "16. Traceability Matrix", 1)
    table(
        doc,
        ["Business requirement", "Technical requirements", "Acceptance"],
        [
            ("BR-1 Conversational interview", "TR-API-3, TR-AG-9, TR-AG-14", "AC-2"),
            ("BR-2 ≥ 8 questions / ≥ 4 days", "TR-AG-2, TR-AG-3", "AC-2"),
            ("BR-3 Follow-up questions", "TR-AG-5, TR-AG-6", "AC-3"),
            ("BR-4 Context retention", "TR-API-3, TR-AG-9", "AC-4"),
            ("BR-5 Personalisation", "TR-AG-1, TR-AG-4, TR-AG-8", "AC-6"),
            ("BR-6 Structured feedback", "TR-AG-12, TR-AG-13, TR-API-5", "AC-5"),
            ("BR-7 API contract", "TR-API-1 … TR-API-10", "AC-1, AC-7"),
            ("BR-8 Difficulty adaptation", "TR-AG-8, TR-AG-11", "AC-6"),
            ("BR-9 Probe struggle areas", "TR-AG-1, TR-AG-7", "AC-6"),
        ],
        widths=[2.1, 2.6, 1.6],
    )

    h(doc, "17. Glossary", 1)
    table(
        doc,
        ["Term", "Definition"],
        [
            ("Mission", "A day-level assignment in the cohort, with pass state and attempt count"),
            ("Signal", "An aggregate learner metric such as commit days or first-try completions"),
            ("Coverage", "Number of questions asked and distinct curriculum days touched in a session"),
            ("Follow-up", "A question generated from the content of the candidate's previous answer"),
            ("Session", "One interview, identified by sessionId, from first request to done = true"),
            ("RAG", "Retrieval-Augmented Generation — grounding model output in retrieved source material"),
            ("MCP", "Model Context Protocol — a standard for exposing tools and context to models"),
            ("Phase", "Stage of the interview: warmup, core, deep-dive, or wrap-up"),
        ],
        widths=[1.3, 5.0],
    )


def main():
    output = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_OUTPUT
    curriculum = json.load(open("curriculum.json"))
    candidates = json.load(open("candidates.json"))

    doc = Document()
    set_base_styles(doc)
    section = doc.sections[0]
    section.left_margin = section.right_margin = Inches(0.9)
    add_footer_page_numbers(doc)

    cover(doc)
    toc(doc)
    part_business(doc, curriculum, candidates)
    part_technical(doc, curriculum, candidates)

    doc.save(output)
    print(f"wrote {output}")


if __name__ == "__main__":
    main()
