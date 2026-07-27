"""
Grounded follow-up Q&A layer over an already-generated TriageReport.

By design this is grounded-only: it answers questions using the finished
triage report (plus the original parsed failures) as fixed context, and
does NOT re-trigger the RAG/hierarchy tools with new queries. The README's
"Future Improvements" section calls out extending this into a fully
agentic follow-up loop as a later step - this is the intentional v1 scope,
not a shortcut.

Usage (see app.py for the wired-up Streamlit version):

    report = run_triage_agent(failures)
    session = QASession(report, failures)
    answer = session.ask("why was F3 flagged?")
    follow_up = session.ask("what about F5?")
"""

import json
import os

from google import genai
from dotenv import load_dotenv

from src.schemas import FailureRecord, TriageReport

load_dotenv()
client = genai.Client(api_key=os.environ["GOOGLE_API_KEY"])

MODEL_NAME = "gemini-3.1-flash-lite"

SYSTEM_INSTRUCTION = """You are answering follow-up questions about a UVM \
verification triage report that has already been generated.

You must ground every answer ONLY in the triage report and original \
failure list provided in the conversation. Do not invent new root causes, \
new failures, or new spec details that are not already present in that \
context.

If a question asks about something the report doesn't cover (e.g. a \
failure ID that doesn't exist, or a level of detail the report didn't \
capture), say so plainly instead of guessing.

Keep answers concise and specific - reference failure IDs (e.g. "F3") and \
cluster root causes by name where relevant. Respond in plain prose, not \
JSON - this is a conversational answer, not a structured report.
"""


class QASession:
    """
    One Q&A conversation grounded on a single triage report.

    Conversation history across questions is handled by chaining Gemini's
    previous_interaction_id, so follow-ups like "what about F5?" resolve
    correctly without the caller needing to resend earlier turns.
    """

    def __init__(self, report: TriageReport, failures: list[FailureRecord]):
        self._interaction_id: str | None = None
        self._grounding_context = self._build_context(report, failures)

    @staticmethod
    def _build_context(report: TriageReport, failures: list[FailureRecord]) -> str:
        failures_json = json.dumps([f.model_dump() for f in failures], indent=2)
        report_json = json.dumps(report.model_dump(), indent=2)
        return (
            f"=== ORIGINAL PARSED FAILURES ===\n{failures_json}\n\n"
            f"=== GENERATED TRIAGE REPORT ===\n{report_json}"
        )

    def ask(self, question: str) -> str:
        """Ask a follow-up question and return a grounded text answer."""
        if not question or not question.strip():
            return "Please ask a question about the triage report."

        if self._interaction_id is None:
            # First question: seed the conversation with the full grounding
            # context alongside it, so the model has the report in-context
            # for this and every subsequent turn in the chain.
            interaction = client.interactions.create(
                model=MODEL_NAME,
                system_instruction=SYSTEM_INSTRUCTION,
                input=(
                    f"{self._grounding_context}\n\n"
                    f"=== QUESTION ===\n{question}"
                ),
            )
        else:
            # Follow-up: prior turns (including the grounding context) are
            # carried via previous_interaction_id, so only the new question
            # needs to be sent.
            interaction = client.interactions.create(
                model=MODEL_NAME,
                previous_interaction_id=self._interaction_id,
                input=question,
            )

        self._interaction_id = interaction.id

        answer = interaction.output_text.strip()
        if not answer:
            return (
                "I wasn't able to generate an answer for that question - "
                "try rephrasing it or asking about a specific failure ID."
            )
        return answer

    def reset(self) -> None:
        """Start a fresh conversation (keeps the same grounding context)."""
        self._interaction_id = None