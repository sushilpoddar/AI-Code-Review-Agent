"""CLI entry point for the AI Code Review Agent."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import typer

app = typer.Typer(
    name="ai-code-reviewer",
    help="AI-powered code review using Groq (llama-3.3-70b) or Ollama (qwen2.5-coder).",
    add_completion=False,
)


def _ensure_env() -> None:
    """Warn the user if the .env file doesn't exist yet."""
    env_path = Path(__file__).parent / ".env"
    if not env_path.exists():
        example = Path(__file__).parent / ".env.example"
        typer.echo(
            typer.style(
                f"Warning: .env file not found at {env_path}\n"
                f"Copy {example} to .env and fill in your API keys.",
                fg=typer.colors.YELLOW,
            )
        )


@app.command()
def review(
    pr: str = typer.Option(None, "--pr", help="GitHub PR URL to review"),
    file: str = typer.Option(None, "--file", help="Local file, directory, or .diff to review"),
    context_dir: str = typer.Option(
        None, "--context-dir", "-c",
        help="Folder to read for service context before reviewing (e.g. the repo root).",
    ),
    post_comment: bool = typer.Option(False, "--post-comment", help="Post review as GitHub PR comment"),
    output: str = typer.Option(None, "--output", "-o", help="Save report to this file path"),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Show detailed progress"),
    provider: str = typer.Option(None, "--provider", help="LLM provider: groq|ollama (overrides config)"),
) -> None:
    """Review a GitHub PR or local file for bugs, security issues, and style.

    Use --context-dir to give the model knowledge of the broader service before
    reviewing a PR or isolated diff — this dramatically improves review quality.
    """
    _ensure_env()

    if not pr and not file:
        typer.echo("Error: provide --pr <url> or --file <path>", err=True)
        raise typer.Exit(1)
    if pr and file:
        typer.echo("Error: --pr and --file are mutually exclusive", err=True)
        raise typer.Exit(1)

    if provider:
        import os
        os.environ["LLM_PROVIDER"] = provider

    asyncio.run(_run(
        pr=pr,
        file=file,
        context_dir=context_dir,
        post_comment=post_comment,
        output=output,
        verbose=verbose,
    ))


async def _run(
    pr: str | None,
    file: str | None,
    context_dir: str | None,
    post_comment: bool,
    output: str | None,
    verbose: bool,
) -> None:
    # Late imports so config overrides (provider env var) are applied first
    from agent.github_client import fetch_pr_diff, post_pr_comment
    from agent.reviewer import run_review
    from config import settings
    from utils.context_builder import ServiceContext, build_context
    from utils.parser import count_total_lines, parse_github_diff, read_diff_file, read_local_file

    source_label: str
    chunks = []
    context: ServiceContext | None = None

    try:
        # ── 1. Load service context (if provided) ──────────────────────────
        if context_dir:
            typer.echo(f"Reading service context from: {context_dir}")
            context = build_context(context_dir, max_total_chars=settings.MAX_CONTEXT_CHARS)
            if context.is_empty():
                typer.echo(typer.style(
                    "Warning: no readable files found in context folder.",
                    fg=typer.colors.YELLOW,
                ))
            else:
                typer.echo(
                    typer.style(
                        f"  Loaded {len(context.files)} context file(s) "
                        f"({sum(len(f.content) for f in context.files):,} chars)",
                        fg=typer.colors.CYAN,
                    )
                )
                if verbose:
                    for cf in context.files:
                        typer.echo(f"    • {cf.path}")

        # ── 2. Fetch the code to review ────────────────────────────────────
        if pr:
            typer.echo(f"Fetching PR: {pr}")
            pr_info = fetch_pr_diff(pr)
            source_label = f"PR #{pr_info.number} – {pr_info.title} by @{pr_info.author}"
            chunks = parse_github_diff(pr_info.diff, settings.MAX_DIFF_CHARS)
            if not chunks:
                typer.echo("No reviewable files found in the PR diff.")
                raise typer.Exit(0)
        else:
            assert file is not None
            p = Path(file)
            source_label = str(p)
            if file.endswith((".diff", ".patch")):
                chunks = read_diff_file(file, settings.MAX_DIFF_CHARS)
            else:
                chunks = read_local_file(file, settings.MAX_DIFF_CHARS)

        typer.echo(f"Reviewing {len(chunks)} chunk(s) ({count_total_lines(chunks)} lines)...")

        # ── 3. Run the review ──────────────────────────────────────────────
        report = await run_review(
            chunks,
            source=source_label,
            context=context,
            verbose=verbose,
        )

    except (ValueError, FileNotFoundError, RuntimeError) as exc:
        typer.echo(typer.style(f"Error: {exc}", fg=typer.colors.RED), err=True)
        raise typer.Exit(1)
    except KeyboardInterrupt:
        typer.echo("\nAborted.")
        raise typer.Exit(130)

    # Print to stdout
    typer.echo("\n" + report + "\n")

    # Save to file if requested
    if output:
        Path(output).write_text(report)
        typer.echo(typer.style(f"Report saved to: {output}", fg=typer.colors.GREEN))

    # Post as GitHub comment if requested
    if post_comment and pr:
        try:
            typer.echo("Posting review to GitHub...")
            comment_url = post_pr_comment(pr, report)
            typer.echo(typer.style(f"Comment posted: {comment_url}", fg=typer.colors.GREEN))
        except RuntimeError as exc:
            typer.echo(typer.style(f"Failed to post comment: {exc}", fg=typer.colors.RED), err=True)
    elif post_comment and not pr:
        typer.echo("Warning: --post-comment has no effect without --pr", err=True)


@app.command()
def check_config() -> None:
    """Verify that API keys and configuration are set correctly."""
    _ensure_env()
    from config import settings

    rows = [
        ("LLM Provider", settings.LLM_PROVIDER),
        ("Groq API Key", "✓ set" if settings.GROQ_API_KEY else "✗ missing"),
        ("Groq Model", settings.GROQ_MODEL),
        ("Ollama URL", settings.OLLAMA_BASE_URL),
        ("Ollama Model", settings.OLLAMA_MODEL),
        ("GitHub Token", "✓ set" if settings.GITHUB_TOKEN else "✗ missing (only needed for --pr and --post-comment)"),
    ]
    for key, val in rows:
        color = typer.colors.GREEN if "✓" in str(val) or "✗" not in str(val) else typer.colors.RED
        typer.echo(f"  {key:<20} {typer.style(str(val), fg=color)}")


if __name__ == "__main__":
    app()
