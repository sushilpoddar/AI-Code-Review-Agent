"""All LLM prompt templates for the code review agent."""

SYSTEM_BASE = """You are an expert senior software engineer performing a thorough code review.
Think step-by-step before giving your final answer. Be specific: cite line numbers or code
snippets when pointing out issues. Be concise but complete."""

# Injected when a --context-dir is provided. Kept separate so it can be
# prepended to any pass without altering the pass template itself.
CONTEXT_PREAMBLE = """{context_text}

---
Use the service context above to understand the codebase conventions, existing patterns,
data models, and architecture BEFORE reviewing the diff below. Flag issues that are
inconsistent with the established patterns in this service.
---
"""

# ---------------------------------------------------------------------------
# Pass 1 – Security
# ---------------------------------------------------------------------------

SECURITY_SCAN = """## Task: Security Vulnerability Scan

Analyze the following code diff/snippet for security vulnerabilities.

Categories to check (think through each one):
- SQL injection
- XSS / HTML injection
- Command injection / shell injection
- Hardcoded secrets, API keys, passwords, or tokens
- Insecure deserialization
- Path traversal / directory traversal
- Improper authentication or authorization checks
- Sensitive data exposure (PII, credentials in logs)
- Use of deprecated or insecure cryptographic functions
- SSRF (Server-Side Request Forgery)
- Insecure dependencies or imports

For each issue found:
1. State the vulnerability type
2. Quote the relevant code
3. Explain the risk
4. Suggest the fix

If no vulnerabilities are found, say: "No security issues detected."

---
CODE:
{code}
---

Respond in this exact JSON structure:
{{
  "issues": [
    {{
      "severity": "Critical|High|Medium|Low",
      "type": "vulnerability type",
      "location": "file:line or description",
      "description": "what the issue is",
      "snippet": "relevant code snippet",
      "fix": "how to fix it"
    }}
  ],
  "summary": "one-sentence summary"
}}"""

# ---------------------------------------------------------------------------
# Pass 2 – Bug detection
# ---------------------------------------------------------------------------

BUG_DETECTION = """## Task: Bug and Logic Error Detection

Analyze the following code diff/snippet for bugs and logic errors.

Categories to check:
- Off-by-one errors
- Null / None dereferences
- Incorrect boolean logic
- Race conditions or concurrency issues
- Unhandled exceptions or missing error handling
- Resource leaks (unclosed files, connections, etc.)
- Incorrect variable scope or shadowing
- Wrong data types or type coercion issues
- Infinite loops or missing break conditions
- Incorrect algorithm logic

For each bug found:
1. Describe the bug clearly
2. Quote the problematic code
3. Explain what will go wrong at runtime
4. Provide corrected code

---
CODE:
{code}
---

Respond in this exact JSON structure:
{{
  "issues": [
    {{
      "severity": "Critical|High|Medium|Low",
      "type": "bug type",
      "location": "file:line or description",
      "description": "what the bug is and what will break",
      "snippet": "problematic code",
      "fix": "corrected code or approach"
    }}
  ],
  "summary": "one-sentence summary"
}}"""

# ---------------------------------------------------------------------------
# Pass 3 – Style & best practices
# ---------------------------------------------------------------------------

STYLE_REVIEW = """## Task: Code Style and Best Practices Review

Analyze the following code diff/snippet for style issues and best-practice violations.

Categories to check:
- Naming conventions (variables, functions, classes)
- Function/method length and single responsibility
- Code duplication (DRY violations)
- Missing or insufficient docstrings/comments
- Magic numbers or hardcoded values that should be constants
- Unnecessary complexity (can be simplified)
- Performance issues (N+1 queries, inefficient loops, unnecessary work)
- Missing input validation at boundaries
- Test coverage gaps (if tests are present, are edge cases covered?)
- Deprecated patterns or APIs
- Logging and observability gaps

For each issue found rate it Low or Medium (style issues are rarely High/Critical).

---
CODE:
{code}
---

Respond in this exact JSON structure:
{{
  "issues": [
    {{
      "severity": "Medium|Low",
      "type": "style/performance/best-practice",
      "location": "file:line or description",
      "description": "what and why it matters",
      "snippet": "relevant code",
      "fix": "suggested improvement"
    }}
  ],
  "summary": "one-sentence summary"
}}"""

# ---------------------------------------------------------------------------
# Pass 4 – Final synthesis
# ---------------------------------------------------------------------------

FINAL_SUMMARY = """## Task: Final Code Review Summary

You have been given the raw findings from three automated code review passes:
1. Security scan
2. Bug detection
3. Style and best practices

Your job is to:
1. De-duplicate overlapping findings
2. Combine them into a final structured Markdown report
3. Assign an overall quality score from 0 (terrible) to 100 (perfect)

Scoring guide:
- Start at 100
- Critical issue: -20 each
- High issue: -10 each
- Medium issue: -3 each
- Low issue: -1 each
- Minimum score: 0

---
SECURITY FINDINGS:
{security}

BUG FINDINGS:
{bugs}

STYLE FINDINGS:
{style}

METADATA:
- Source: {source}
- Lines reviewed: {lines}
---

Produce the final review in this exact Markdown format:

## 🔍 Code Review Report

**Source:** {source}
**Reviewed:** {lines} lines
**Score:** <score>/100

---

### 🔴 Critical Issues
<list each critical issue as: - **[type]** `location`: description. *Fix:* suggestion>
_(or: None found)_

### 🟠 High Priority
<list each high issue>
_(or: None found)_

### 🟡 Medium Priority
<list each medium issue>
_(or: None found)_

### 🟢 Suggestions (Low)
<list each low/style suggestion>
_(or: None found)_

---

### ✅ Summary
<2-4 sentence overall assessment mentioning the most important finding and overall code quality>

**Score: <score>/100**"""
