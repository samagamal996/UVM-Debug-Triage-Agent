"""
Parses raw UVM simulation logs into structured FailureRecord objects.

Only UVM_ERROR and UVM_FATAL lines are treated as failures. UVM_INFO/UVM_WARNING
lines are ignored for triage purposes (deterministic, no LLM involved here).

Expected line format:
UVM_ERROR <file>(<line>) @ <time>: <hierarchy.path> [<TAG>] <message>
UVM_FATAL <file>(<line>) @ <time>: <hierarchy.path> [<TAG>] <message>

Some lines (like the top-level UVM_FATAL) may omit a file(line) segment or have
a shorter hierarchy path - the regex tolerates both.
"""

import re
from src.schemas import FailureRecord

# Matches: SEVERITY [optional file(line)] @ TIME: HIERARCHY_PATH [TAG] MESSAGE
_FAILURE_PATTERN = re.compile(
    r"^(?P<severity>UVM_ERROR|UVM_FATAL)"
    r"(?:\s+\S+\(\d+\))?"           # optional "file.sv(123)"
    r"\s*@\s*(?P<time>\d+):\s*"
    r"(?P<path>[\w.]+)"
    r"\s*(?:\[(?P<tag>[^\]]+)\])?"
    r"\s*(?P<message>.*)$"
)


def parse_log(log_text: str) -> list[FailureRecord]:
    """
    Parse raw UVM log text and return a list of FailureRecord objects,
    one per UVM_ERROR/UVM_FATAL line, in the order they appear (which is
    also chronological order in a real UVM log).
    """
    failures: list[FailureRecord] = []
    counter = 1

    for raw_line in log_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        match = _FAILURE_PATTERN.match(line)
        if not match:
            continue

        severity = match.group("severity")
        time_ns = int(match.group("time"))
        path = match.group("path")
        tag = match.group("tag") or ""
        message = match.group("message").strip()

        full_message = f"[{tag}] {message}" if tag else message

        failures.append(
            FailureRecord(
                id=f"F{counter}",
                timestamp=time_ns,
                severity=severity,
                component_path=path,
                message=full_message,
            )
        )
        counter += 1

    return failures


if __name__ == "__main__":
    # Quick manual test against the synthetic log
    with open("data/synthetic_log.txt", "r") as f:
        text = f.read()

    results = parse_log(text)
    print(f"Parsed {len(results)} failures:\n")
    for r in results:
        print(f"  {r.id} | t={r.timestamp}ns | {r.severity} | {r.component_path}")
        print(f"      -> {r.message}\n")
