"""
The core triage agent: takes parsed UVM failures and, using Gemini's
tool-calling (via the Interactions API), investigates and clusters them
into root-cause hypotheses.

This is the "Agent" piece of the RAG + Agents + Output Parser combo - the
model decides WHICH tool to call and WHEN based on intermediate results,
rather than following one fixed pipeline.
"""

import os
import json
from google import genai
from dotenv import load_dotenv
from pydantic import ValidationError

from src.schemas import FailureRecord, TriageReport
from src.api_utils import create_interaction_with_retry
from src.tools import (
    get_component_ancestors,
    compare_hierarchy_proximity,
    retrieve_module_spec,
)

load_dotenv()
client = genai.Client(api_key=os.environ["GOOGLE_API_KEY"])

MODEL_NAME = "gemini-3.1-flash-lite"
MAX_TOOL_ITERATIONS = 15


def _create_interaction(verbose: bool = True, **kwargs):
    return create_interaction_with_retry(client, verbose=verbose, **kwargs)

# Map tool name (as the model will call it) -> actual python function
TOOL_REGISTRY = {
    "get_component_ancestors": get_component_ancestors,
    "compare_hierarchy_proximity": compare_hierarchy_proximity,
    "retrieve_module_spec": retrieve_module_spec,
}

# Function declarations describing each tool's schema (Interactions API format)
TOOLS = [
    {
        "type": "function",
        "name": "get_component_ancestors",
        "description": (
            "Return the ancestor hierarchy of a component, from immediate "
            "parent to root. Use this to understand where a failing "
            "component sits in the testbench tree."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "component_path": {
                    "type": "string",
                    "description": "Full hierarchy path, e.g. 'tb.dut.u_fifo.u_ctrl'",
                }
            },
            "required": ["component_path"],
        },
    },
    {
        "type": "function",
        "name": "compare_hierarchy_proximity",
        "description": (
            "Compare two component paths and return how closely related "
            "they are in the hierarchy (shared_depth). Higher shared_depth "
            "means more likely part of the same subsystem, but this alone "
            "does NOT prove a causal relationship - cross-check with timing "
            "and spec context."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "path1": {"type": "string"},
                "path2": {"type": "string"},
            },
            "required": ["path1", "path2"],
        },
    },
    {
        "type": "function",
        "name": "retrieve_module_spec",
        "description": (
            "Retrieve the most relevant module spec/documentation chunk for "
            "a query (module name, assertion name, or failure message). Use "
            "this to understand what a module is supposed to guarantee "
            "before hypothesizing a root cause."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
            },
            "required": ["query"],
        },
    },
]

SYSTEM_INSTRUCTION = """You are a UVM verification debug triage agent.

You will be given a list of parsed failures (UVM_ERROR/UVM_FATAL) from one
simulation regression run, each with an id, timestamp (ns), severity,
component_path, and message.

Your job:
1. Investigate the failures using the available tools - check hierarchy
   proximity between failures and retrieve module spec context as needed.
   Decide which tools to call and in what order based on what you find;
   do not follow a fixed sequence.
2. Group failures that likely share ONE root cause into a cluster. A cluster
   should have a primary_failure_id (the earliest/most upstream failure) and
   related_failure_ids (downstream symptoms of the same root cause).
3. Do NOT cluster failures together just because they are in the same
   simulation run - only cluster them if hierarchy proximity, timing order,
   and spec context genuinely support a shared root cause. Two failures with
   the same hierarchy proximity can still be unrelated (e.g. different
   subsystems that happen to sit at the same tree depth).
4. MANDATORY: before including ANY failure in a cluster, you MUST call
   retrieve_module_spec for that failure's own component - not just the
   primary failure's component. A high shared_depth from
   compare_hierarchy_proximity is NOT sufficient evidence on its own; it is
   only a candidate signal. You must confirm via that failure's own spec
   context that it is plausibly downstream of the proposed root cause before
   including it. If you have not called retrieve_module_spec for a
   component, you may not include failures from that component in a cluster.
5. Any failure that does not clearly belong to any cluster should be listed
   in unclustered_failure_ids instead of being forced into a cluster.
6. Once your investigation is complete, respond with ONLY a JSON object

{
  "total_failures_parsed": <int>,
  "clusters": [
    {
      "primary_failure_id": "<str>",
      "related_failure_ids": [<str>, ...],
      "likely_root_cause": "<str>",
      "suggested_fix_location": "<str>",
      "confidence": <float 0-1>,
      "reasoning": "<str>",
      "supporting_spec_context": "<str or null>"
    }
  ],
  "unclustered_failure_ids": [<str>, ...]
}
"""


def _execute_tool_call(name: str, args: dict) -> dict:
    """Execute a tool by name and return its result."""
    func = TOOL_REGISTRY[name]
    return func(**args)


def _extract_json(text: str) -> dict:
    """
    Parse the model's final response into a dict, tolerating markdown code
    fences (```json ... ``` or ``` ... ```) that the model sometimes wraps
    the JSON in despite being told not to.
    """
    cleaned = text.strip()

    if not cleaned:
        raise ValueError(
            "Model returned an empty final response. This usually means the "
            "agent loop ended on a turn that was still a function_call step "
            "rather than a finished text answer - check MAX_TOOL_ITERATIONS "
            "and the loop's exit condition."
        )

    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`").strip()
        if cleaned.startswith("json"):
            cleaned = cleaned[4:].strip()

    try:
        return json.loads(cleaned)
    except json.JSONDecodeError as e:
        raise ValueError(
            f"Model's final response was not valid JSON.\n"
            f"--- raw response ---\n{text}\n---------------------"
        ) from e


def run_triage_agent(failures: list[FailureRecord], verbose: bool = True) -> TriageReport:
    """
    Run the full agent investigation loop over a list of parsed failures
    and return a validated TriageReport.
    """
    failures_json = json.dumps([f.model_dump() for f in failures], indent=2)

    interaction = _create_interaction(
        verbose=verbose,
        model=MODEL_NAME,
        system_instruction=SYSTEM_INSTRUCTION,
        input=(
            f"Here are the parsed failures from this regression run:\n\n"
            f"{failures_json}\n\nBegin your investigation."
        ),
        tools=TOOLS,
    )

    for iteration in range(MAX_TOOL_ITERATIONS):
        function_call_steps = [s for s in interaction.steps if s.type == "function_call"]

        if not function_call_steps:
            # Model has finished investigating; final text should follow.
            break

        if verbose:
            print(f"[Agent] Iteration {iteration + 1}: {len(function_call_steps)} tool call(s)")

        function_results = []
        for step in function_call_steps:
            tool_name = step.name
            tool_args = step.arguments

            if verbose:
                print(f"[Agent] Calling tool: {tool_name}({tool_args})")

            try:
                tool_result = _execute_tool_call(tool_name, tool_args)
            except Exception as e:
                # Surface tool errors back to the model instead of crashing,
                # so it can recover (e.g. retry with different args).
                tool_result = {"error": str(e)}
                if verbose:
                    print(f"[Agent] Tool error: {e}\n")
            else:
                if verbose:
                    print(f"[Agent] Tool result: {tool_result}\n")

            function_results.append({
                "type": "function_result",
                "name": tool_name,
                "call_id": step.id,
                "result": [{"type": "text", "text": json.dumps(tool_result)}],
            })

        interaction = _create_interaction(
            verbose=verbose,
            model=MODEL_NAME,
            previous_interaction_id=interaction.id,
            tools=TOOLS,
            input=function_results,
        )
    else:
        # Loop exhausted without breaking: the agent still had pending tool
        # calls it never got to resolve. Rather than silently falling
        # through with a half-finished `interaction`, fail loudly with a
        # clear diagnosis.
        pending = [s.name for s in interaction.steps if s.type == "function_call"]
        raise RuntimeError(
            f"Agent did not finish investigating within {MAX_TOOL_ITERATIONS} "
            f"iterations (still had pending tool call(s): {pending}). "
            f"Increase MAX_TOOL_ITERATIONS or simplify the investigation."
        )

    # Final response should now be plain text JSON matching TriageReport
    final_text = interaction.output_text.strip()

    if verbose:
        print(f"[Agent] Investigation complete after {iteration + 1} iteration(s).\n")

    def _repair(reason: str, prior_interaction_id: str) -> TriageReport:
        """
        Ask the model to reformat its last answer to match TriageReport
        exactly, quoting the real schema so it can't invent its own field
        names. Used both when the answer isn't JSON at all and when it's
        JSON but fails Pydantic validation.
        """
        if verbose:
            print(f"[Agent] {reason} - requesting reformat...\n")

        schema_json = json.dumps(TriageReport.model_json_schema(), indent=2)

        repair_interaction = _create_interaction(
            verbose=verbose,
            model=MODEL_NAME,
            previous_interaction_id=prior_interaction_id,
            input=(
                f"{reason} Convert the exact same findings into ONLY a JSON "
                f"object that matches this JSON Schema exactly - use these "
                f"field names precisely, do not invent your own structure, "
                f"no markdown, no headers, no commentary, no code fences, "
                f"raw JSON only:\n\n{schema_json}"
            ),
        )
        repaired_dict = _extract_json(repair_interaction.output_text.strip())
        return TriageReport(**repaired_dict)  # let this raise if still broken

    try:
        report_dict = _extract_json(final_text)
    except ValueError:
        # The model answered in prose instead of JSON despite the system
        # instruction.
        return _repair("Your previous answer was not valid JSON.", interaction.id)

    try:
        return TriageReport(**report_dict)
    except ValidationError as e:
        # The model returned valid JSON but with the wrong field names/shape.
        return _repair(
            f"Your previous JSON answer did not match the required schema "
            f"(validation errors: {e}).",
            interaction.id,
        )


if __name__ == "__main__":
    from src.log_parser import parse_log

    with open("data/synthetic_log.txt", "r") as f:
        log_text = f.read()

    failures = parse_log(log_text)
    print(f"Parsed {len(failures)} failures. Running agent...\n")

    report = run_triage_agent(failures)

    print("\n=== FINAL TRIAGE REPORT ===")
    print(json.dumps(report.model_dump(), indent=2))