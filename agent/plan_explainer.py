"""Explain SQLMesh plan diffs using Claude."""

import anthropic

from .introspection import get_context
from .llm_logger import logged_create


def get_plan_summary(project_path: str = ".", environment: str = "dev") -> dict:
    """Run sqlmesh plan programmatically and collect diff information."""
    ctx = get_context(project_path)
    plan = ctx.plan(environment=environment, no_prompts=True, skip_backfill=True)

    if not plan.context_diff.has_changes:
        return {"has_changes": False, "added": [], "removed": [], "modified": {}}

    added = [str(s) for s in plan.context_diff.added]
    removed = list(str(s) for s in plan.context_diff.removed_snapshots.keys())

    diffs = {}
    for name in plan.context_diff.modified_snapshots:
        try:
            text = plan.context_diff.text_diff(name)
            if text:
                diffs[str(name)] = text
        except Exception:
            diffs[str(name)] = "(diff unavailable)"

    return {
        "has_changes": True,
        "added": added,
        "removed": removed,
        "modified": diffs,
    }


def explain_plan(project_path: str = ".", environment: str = "dev") -> dict:
    """Get plan summary and use Claude to explain the impact."""
    summary = get_plan_summary(project_path, environment)

    if not summary["has_changes"]:
        return {
            "has_changes": False,
            "explanation": "No changes detected. The environment is up to date.",
        }

    # Build prompt from diff data
    parts = []
    if summary["added"]:
        parts.append(f"**New models:** {', '.join(summary['added'])}")
    if summary["removed"]:
        parts.append(f"**Removed models:** {', '.join(summary['removed'])}")
    if summary["modified"]:
        for name, diff in summary["modified"].items():
            parts.append(f"**Modified: {name}**\n```\n{diff}\n```")

    diff_text = "\n\n".join(parts)

    client = anthropic.Anthropic()
    response = logged_create(
        client,
        model="claude-sonnet-4-20250514",
        max_tokens=2048,
        system=(
            "You are a data engineering expert. Explain what this SQLMesh plan will do "
            "in plain English. Focus on the impact: what data will change, what models "
            "are affected downstream, and any risks to be aware of."
        ),
        messages=[{"role": "user", "content": diff_text}],
    )

    return {
        "has_changes": True,
        "added": summary["added"],
        "removed": summary["removed"],
        "modified": list(summary["modified"].keys()),
        "explanation": response.content[0].text,
    }
