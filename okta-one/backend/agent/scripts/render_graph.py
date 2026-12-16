#!/usr/bin/env python3
"""
render_graph.py — Render the compiled agent graph as Mermaid (.mmd) and PNG.

Produces a visual representation of the LangGraph agent topology that can be
attached to the project README. Uses xray=True so compiled subgraphs (the
skill execution pipeline) are expanded inline rather than shown as opaque
nodes.

Importing the agent triggers full ServiceContainer wiring (DB, MCP, AWS),
so a configured backend/agent/.env is required.

Usage:
    # Render both .mmd and .png into backend/agent/docs/
    uv run python scripts/render_graph.py

    # Custom output directory
    uv run python scripts/render_graph.py --out-dir /tmp/graph

    # Only the Mermaid source (no network call to mermaid.ink)
    uv run python scripts/render_graph.py --mermaid-only

    # Only the PNG
    uv run python scripts/render_graph.py --png-only
"""
import argparse
import os
import sys

SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
AGENT_DIR = os.path.abspath(os.path.join(SCRIPTS_DIR, ".."))
DEFAULT_OUT_DIR = os.path.join(AGENT_DIR, "docs")


def _load_compiled_graph():
    """Import the compiled graph from backend/agent/graph.py.

    Adds the agent root to sys.path so `from graph import compiled_graph`
    works regardless of the caller's cwd.
    """
    if AGENT_DIR not in sys.path:
        sys.path.insert(0, AGENT_DIR)
    from graph import compiled_graph  # noqa: E402

    return compiled_graph


def _write_mermaid(graph, out_path: str) -> None:
    text = graph.draw_mermaid()
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(text)
    print(f"wrote {out_path} ({len(text)} chars)")


def _write_png(graph, out_path: str) -> None:
    png = graph.draw_mermaid_png()
    with open(out_path, "wb") as f:
        f.write(png)
    print(f"wrote {out_path} ({len(png)} bytes)")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument(
        "--out-dir",
        default=DEFAULT_OUT_DIR,
        help=f"Output directory (default: {DEFAULT_OUT_DIR})",
    )
    parser.add_argument(
        "--name",
        default="agent_graph",
        help="Base filename without extension (default: agent_graph)",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--mermaid-only", action="store_true", help="Skip PNG render")
    mode.add_argument("--png-only", action="store_true", help="Skip Mermaid source")
    args = parser.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)

    compiled = _load_compiled_graph()
    # xray=True expands the compiled skill_subgraph inline so its nodes
    # (load_skill, retrieval_executor, model_node, hitl_gate, execute_tool,
    # collect_result) appear in the rendered topology.
    graph = compiled.get_graph(xray=True)

    mmd_path = os.path.join(args.out_dir, f"{args.name}.mmd")
    png_path = os.path.join(args.out_dir, f"{args.name}.png")

    if not args.png_only:
        _write_mermaid(graph, mmd_path)
    if not args.mermaid_only:
        _write_png(graph, png_path)

    return 0


if __name__ == "__main__":
    sys.exit(main())
