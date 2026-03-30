"""Interactive CLI for the SQLMesh AI assistant."""

import sys
from dotenv import load_dotenv

load_dotenv()

from . import (
    execute_query,
    explain_lineage,
    explain_plan,
    format_context_for_llm,
    format_results,
    generate_model,
    generate_query,
    get_column_lineage,
    get_model_lineage,
    introspect_project,
)
from .llm_logger import set_debug, is_debug


HELP_TEXT = """
SQLMesh AI Assistant — Commands:
  /context              Show project models and schema
  /lineage <model>      Explain model lineage (AI-powered)
  /column <model> <col> Trace column-level lineage
  /plan [env]           Explain pending plan changes (AI-powered)
  /generate <desc>      Generate a new model from description
  /models               List all models
  /debug                Toggle LLM debug logging (see prompts, tokens, timing)
  /help                 Show this help
  /quit                 Exit

  Any other input is treated as a natural language question
  that gets converted to SQL and executed.
"""


def _print_models(project_path: str = "."):
    info = introspect_project(project_path)
    print(f"\n{info['model_count']} models in project '{info['project']}':\n")
    for m in info["models"]:
        col_count = len(m["columns"])
        deps = len(m["depends_on"])
        print(f"  {m['name']:40s}  kind={m['kind']:6s}  cols={col_count}  deps={deps}")
        if m["description"]:
            print(f"    {m['description']}")
    print()


def _handle_question(question: str, project_path: str = "."):
    print("\nGenerating SQL...")
    result = generate_query(question, project_path)
    print(f"\n  SQL: {result['sql']}\n")

    confirm = input("Execute? [Y/n] ").strip().lower()
    if confirm in ("", "y", "yes"):
        try:
            data = execute_query(result["sql"], project_path)
            print(f"\n{format_results(data)}\n")
        except Exception as e:
            print(f"\nQuery error: {e}\n")
    else:
        print("Skipped.\n")


def _handle_lineage(args: str, project_path: str = "."):
    model_name = args.strip()
    if not model_name:
        # Show full model graph
        graph = get_model_lineage(project_path)
        print("\nModel dependency graph:\n")
        for model, deps in sorted(graph.items()):
            if deps:
                print(f"  {model} <- {', '.join(deps)}")
            else:
                print(f"  {model} (source)")
        print()
        return

    if not model_name.startswith("tpch."):
        model_name = f"tpch.{model_name}"

    print(f"\nAnalyzing lineage for {model_name}...")
    explanation = explain_lineage(model_name, project_path)
    print(f"\n{explanation}\n")


def _handle_column_lineage(args: str, project_path: str = "."):
    parts = args.strip().split()
    if len(parts) < 2:
        print("Usage: /column <model_name> <column_name>")
        return

    model_name, column_name = parts[0], parts[1]
    if not model_name.startswith("tpch."):
        model_name = f"tpch.{model_name}"

    print(f"\nTracing {model_name}.{column_name}...")
    result = get_column_lineage(model_name, column_name, project_path)

    if "error" in result:
        print(f"  Error: {result['error']}\n")
        return

    if not result["upstream"]:
        print("  No upstream dependencies found (source column).\n")
        return

    print(f"\n  {model_name}.{column_name} comes from:")
    for upstream_model, cols in result["upstream"].items():
        print(f"    {upstream_model}: {', '.join(cols)}")
    print()


def _handle_plan(args: str, project_path: str = "."):
    env = args.strip() or "dev"
    print(f"\nAnalyzing plan for environment '{env}'...")
    result = explain_plan(project_path, env)

    if not result["has_changes"]:
        print(f"  {result['explanation']}\n")
        return

    print(f"\n{result['explanation']}\n")


def _handle_generate(args: str, project_path: str = "."):
    description = args.strip()
    if not description:
        print("Usage: /generate <description of the model you want>")
        return

    print("\nGenerating model...")
    result = generate_model(description, project_path)

    print(f"\nSuggested file: {result['suggested_filename']}")
    print(f"\n{result['model_sql']}\n")

    confirm = input("Save this model? [y/N] ").strip().lower()
    if confirm in ("y", "yes"):
        from .model_generator import save_model
        path = save_model(result["model_sql"], result["suggested_filename"], project_path)
        print(f"Saved to {path}\n")
    else:
        print("Discarded.\n")


def main():
    project_path = "."
    if len(sys.argv) > 1:
        project_path = sys.argv[1]

    print("=" * 60)
    print("  SQLMesh AI Assistant")
    print("=" * 60)
    print("  Type /help for commands, or ask a question in plain English.")
    print()

    # Validate project loads
    try:
        info = introspect_project(project_path)
        print(f"  Loaded {info['model_count']} models from '{info['project']}'\n")
    except Exception as e:
        print(f"  Warning: Could not load project: {e}\n")

    while True:
        try:
            user_input = input("sqlmesh-ai> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye!")
            break

        if not user_input:
            continue

        if user_input.startswith("/"):
            cmd, _, args = user_input[1:].partition(" ")
            cmd = cmd.lower()

            if cmd == "quit" or cmd == "exit":
                print("Goodbye!")
                break
            elif cmd == "debug":
                set_debug(not is_debug())
                state = "ON" if is_debug() else "OFF"
                print(f"  LLM debug logging: {state}\n")
                continue
            elif cmd == "help":
                print(HELP_TEXT)
            elif cmd == "context":
                print(format_context_for_llm(project_path))
            elif cmd == "models":
                _print_models(project_path)
            elif cmd == "lineage":
                _handle_lineage(args, project_path)
            elif cmd == "column":
                _handle_column_lineage(args, project_path)
            elif cmd == "plan":
                _handle_plan(args, project_path)
            elif cmd == "generate":
                _handle_generate(args, project_path)
            else:
                print(f"Unknown command: /{cmd}  (type /help)")
        else:
            _handle_question(user_input, project_path)


if __name__ == "__main__":
    main()
