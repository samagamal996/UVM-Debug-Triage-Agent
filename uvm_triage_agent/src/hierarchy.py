"""
Utilities for reasoning about UVM component hierarchy paths.

Component paths look like: "uvm_test_top.tb.dut.u_fifo.u_ctrl"
This module lets the agent answer questions like:
- What are the ancestors of this component?
- Do two components share a common ancestor (and how close)?
"""


def get_ancestors(component_path: str) -> list[str]:
    """
    Return all ancestor paths of a component, from immediate parent up to root.

    Example:
        "tb.dut.u_fifo.u_ctrl" ->
        ["tb.dut.u_fifo", "tb.dut", "tb"]
    """
    parts = component_path.split(".")
    ancestors = []
    for i in range(len(parts) - 1, 0, -1):
        ancestors.append(".".join(parts[:i]))
    return ancestors


def common_ancestor_depth(path1: str, path2: str) -> int:
    """
    Return the number of shared leading path segments between two components.
    Higher number = more closely related in the hierarchy.

    Example:
        "tb.dut.u_fifo.u_ctrl" vs "tb.dut.u_arbiter" -> 2 (share "tb.dut")
        "tb.dut.u_fifo.u_ctrl" vs "tb.dut.u_power_ctrl.u_clk_gate" -> 2 (share "tb.dut")
        "tb.dut.u_fifo.u_ctrl" vs "tb.env.scoreboard" -> 1 (share "tb")
    """
    parts1 = path1.split(".")
    parts2 = path2.split(".")

    shared = 0
    for a, b in zip(parts1, parts2):
        if a == b:
            shared += 1
        else:
            break
    return shared


def share_ancestor(path1: str, path2: str, min_depth: int = 1) -> bool:
    """
    Return True if two components share an ancestor at least min_depth deep.
    Useful as a quick filter before deeper agent reasoning - shared ancestry
    alone does NOT prove a causal relationship, it's just a candidate signal.
    """
    return common_ancestor_depth(path1, path2) >= min_depth


def leaf_name(component_path: str) -> str:
    """Return just the final component name, e.g. 'u_ctrl' from 'tb.dut.u_fifo.u_ctrl'."""
    return component_path.split(".")[-1]


if __name__ == "__main__":
    # Quick manual sanity check using paths from our synthetic log
    a = "uvm_test_top.tb.dut.u_fifo.u_ctrl"
    b = "uvm_test_top.tb.dut.u_arbiter"
    c = "uvm_test_top.tb.dut.u_power_ctrl.u_clk_gate"
    d = "uvm_test_top.tb.env.scoreboard"

    print("Ancestors of u_fifo.u_ctrl:", get_ancestors(a))
    print("Shared depth (fifo, arbiter):", common_ancestor_depth(a, b))
    print("Shared depth (fifo, clk_gate):", common_ancestor_depth(a, c))
    print("Shared depth (fifo, scoreboard):", common_ancestor_depth(a, d))
    print("Leaf name of fifo path:", leaf_name(a))