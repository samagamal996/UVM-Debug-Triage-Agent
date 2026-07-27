"""
Tool functions exposed to the triage agent (src/agent.py) via Gemini's
function-calling.

These are thin, deliberately dumb wrappers around the two real pieces of
logic in this project:
  - src/hierarchy.py  (deterministic path math)
  - src/rag.py         (ChromaDB-backed spec retrieval)

Kept separate from those modules so the *shape* the agent's tool-calling
loop expects (argument names, return dict keys) lives in exactly one place,
independent of how hierarchy.py/rag.py choose to represent things
internally. If either of those modules' internal APIs change, only this
file needs to change - agent.py never has to know.
"""

from src.rag import retrieve_spec
from src.hierarchy import get_ancestors, common_ancestor_depth, leaf_name


def get_component_ancestors(component_path: str) -> list[str]:
    """
    Return the ancestor hierarchy of a component, from immediate parent to
    root. Matches the 'get_component_ancestors' tool declaration in
    src/agent.py exactly (single arg: component_path).
    """
    return get_ancestors(component_path)


def compare_hierarchy_proximity(path1: str, path2: str) -> dict:
    """
    Compare two component paths and report how closely related they are in
    the hierarchy. Matches the 'compare_hierarchy_proximity' tool
    declaration in src/agent.py exactly (path1, path2 -> dict with
    path1/path2/shared_depth/leaf1/leaf2).
    """
    return {
        "path1": path1,
        "path2": path2,
        "shared_depth": common_ancestor_depth(path1, path2),
        "leaf1": leaf_name(path1),
        "leaf2": leaf_name(path2),
    }


def retrieve_module_spec(query: str) -> dict:
    """
    Retrieve the single most relevant module spec chunk for a query
    (module name, assertion name, or failure message). Matches the
    'retrieve_module_spec' tool declaration in src/agent.py exactly
    (query -> dict with module/text).

    Note: only the top-1 result is returned here, since that's what
    agent.py's tool declaration promises the model ("the most relevant
    ... chunk", singular). If you want the agent to be able to compare
    multiple candidate specs in one call, bump n_results here AND update
    the tool description/parameters in agent.py to match - otherwise the
    model won't know a list is possible.
    """
    results = retrieve_spec(query, n_results=1)

    if not results:
        return {
            "module": None,
            "text": f"No spec document found matching query: {query!r}",
        }

    top = results[0]
    return {"module": top["module"], "text": top["text"]}


if __name__ == "__main__":
    # Quick manual sanity check, mirroring the calls seen in real agent runs
    print(retrieve_module_spec("u_fifo"))
    print(retrieve_module_spec("u_power_ctrl"))
    print(
        compare_hierarchy_proximity(
            "uvm_test_top.tb.dut.u_fifo.u_ctrl",
            "uvm_test_top.tb.dut.u_arbiter",
        )
    )
    print(get_component_ancestors("uvm_test_top.tb.dut.u_fifo.u_ctrl"))