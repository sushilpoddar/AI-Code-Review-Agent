"""Core review logic — runs all four passes and assembles the final report."""

from __future__ import annotations

import asyncio
import json
from typing import Any

from agent.prompts import (
    BUG_DETECTION,
    CONTEXT_PREAMBLE,
    FINAL_SUMMARY,
    SECURITY_SCAN,
    STYLE_REVIEW,
    SYSTEM_BASE,
)
from models.llm import chat
from utils.context_builder import ServiceContext
from utils.parser import DiffChunk, count_total_lines


def _build_messages(
    template: str,
    context: ServiceContext | None = None,
    **kwargs: Any,
) -> list[dict]:
    user_content = template.format(**kwargs)
    if context and not context.is_empty():
        preamble = CONTEXT_PREAMBLE.format(context_text=context.as_text())
        user_content = preamble + "\n" + user_content
    return [
        {"role": "system", "content": SYSTEM_BASE},
        {"role": "user", "content": user_content},
    ]


def _safe_parse_json(raw: str) -> dict:
    """Extract JSON from LLM output that may have surrounding prose."""
    raw = raw.strip()
    start = raw.find("{")
    end = raw.rfind("}") + 1
    if start == -1 or end == 0:
        return {"issues": [], "summary": raw[:200]}
    try:
        return json.loads(raw[start:end])
    except json.JSONDecodeError:
        return {"issues": [], "summary": raw[:200]}


async def _run_pass(
    template: str,
    code: str,
    context: ServiceContext | None = None,
) -> dict:
    messages = _build_messages(template, context=context, code=code)
    raw = await chat(messages, temperature=0.1)
    return _safe_parse_json(raw)


async def _review_chunk(
    chunk: DiffChunk,
    context: ServiceContext | None = None,
) -> dict[str, dict]:
    """Run all three analysis passes on a single diff chunk.

    Without context the passes run concurrently (fast).
    With context each prompt is large, so we run sequentially with a small
    pause to stay inside Groq's free-tier tokens-per-minute budget.
    """
    code = f"# File: {chunk.filename}\n\n{chunk.content}"
    has_context = context and not context.is_empty()

    if not has_context:
        security_task = asyncio.create_task(_run_pass(SECURITY_SCAN, code, context))
        bug_task = asyncio.create_task(_run_pass(BUG_DETECTION, code, context))
        style_task = asyncio.create_task(_run_pass(STYLE_REVIEW, code, context))
        security, bugs, style = await asyncio.gather(security_task, bug_task, style_task)
    else:
        security = await _run_pass(SECURITY_SCAN, code, context)
        await asyncio.sleep(3)
        bugs = await _run_pass(BUG_DETECTION, code, context)
        await asyncio.sleep(3)
        style = await _run_pass(STYLE_REVIEW, code, context)

    return {"security": security, "bugs": bugs, "style": style}


def _merge_findings(all_results: list[dict[str, dict]]) -> tuple[str, str, str]:
    """Flatten findings from multiple chunks into three JSON strings."""
    combined: dict[str, list] = {"security": [], "bugs": [], "style": []}
    summaries: dict[str, list[str]] = {"security": [], "bugs": [], "style": []}

    for result in all_results:
        for key in ("security", "bugs", "style"):
            data = result.get(key, {})
            combined[key].extend(data.get("issues", []))
            if data.get("summary"):
                summaries[key].append(data["summary"])

    def _fmt(issues: list, summ: list[str]) -> str:
        return json.dumps({"issues": issues, "summary": " | ".join(summ) or "None"}, indent=2)

    return (
        _fmt(combined["security"], summaries["security"]),
        _fmt(combined["bugs"], summaries["bugs"]),
        _fmt(combined["style"], summaries["style"]),
    )


async def run_review(
    chunks: list[DiffChunk],
    source: str = "unknown",
    context: ServiceContext | None = None,
    verbose: bool = False,
) -> str:
    """Run the full four-pass review and return a Markdown report string."""
    if not chunks:
        return "## 🔍 Code Review Report\n\nNo reviewable code found."

    total_lines = count_total_lines(chunks)

    if verbose:
        ctx_label = f"{len(context.files)} context file(s)" if context and not context.is_empty() else "no context"
        print(f"  Reviewing {len(chunks)} chunk(s) / {total_lines} lines | {ctx_label}")

    all_results: list[dict[str, dict]] = []
    for i, chunk in enumerate(chunks, 1):
        if verbose:
            print(f"  [{i}/{len(chunks)}] Analyzing: {chunk.filename}")
        result = await _review_chunk(chunk, context=context)
        all_results.append(result)
        if i < len(chunks):
            await asyncio.sleep(1.0)

    security_json, bugs_json, style_json = _merge_findings(all_results)

    if verbose:
        print("  Generating final summary...")

    context_note = ""
    if context and not context.is_empty():
        context_note = f"\n- Context folder: {context.root} ({len(context.files)} files read)"

    summary_messages = _build_messages(
        FINAL_SUMMARY,
        context=None,  # summary pass gets findings text, not raw context
        security=security_json,
        bugs=bugs_json,
        style=style_json,
        source=source + context_note,
        lines=str(total_lines),
    )
    report = await chat(summary_messages, temperature=0.2)
    return report
