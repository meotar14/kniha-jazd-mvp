"""Run small pieces of the inline script of app/static/index.html under node (no browser, no DOM).

Functions are cut out of the page by name (brace matching) and run with stubs. This checks logic only;
nothing here renders the page or clicks anything.
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

INDEX_HTML = Path(__file__).resolve().parent.parent / "app" / "static" / "index.html"
NODE = shutil.which("node")

needs_node = pytest.mark.skipif(NODE is None, reason="node is not installed")


def extract_function(source: str, name: str) -> str | None:
    match = re.search(rf"^[ \t]*(async\s+)?function\s+{re.escape(name)}\s*\(", source, re.M)
    if not match:
        return None
    start = source.index("{", match.end())
    depth = 0
    for pos in range(start, len(source)):
        if source[pos] == "{":
            depth += 1
        elif source[pos] == "}":
            depth -= 1
            if depth == 0:
                return source[match.start() : pos + 1]
    raise ValueError(f"unbalanced braces in {name}")


def extract_const(source: str, name: str) -> str | None:
    """A top-level `const NAME = {...};` block of the page (object literal, brace matching)."""
    match = re.search(rf"^[ \t]*const\s+{re.escape(name)}\s*=\s*\{{", source, re.M)
    if not match:
        return None
    start = match.end() - 1
    depth = 0
    for pos in range(start, len(source)):
        if source[pos] == "{":
            depth += 1
        elif source[pos] == "}":
            depth -= 1
            if depth == 0:
                end = source.index(";", pos)
                return source[match.start() : end + 1]
    raise ValueError(f"unbalanced braces in {name}")


def inline_script() -> str:
    html = INDEX_HTML.read_text(encoding="utf-8")
    scripts = re.findall(r"<script>(.*?)</script>", html, re.S)
    assert scripts, "no inline script found"
    return max(scripts, key=len)


def run_node(stubs: str, function_names: list[str], scenario: str):
    """Compose stubs + the named functions from the page + scenario (an async body that console.logs one JSON line)."""
    script = inline_script()
    parts = [stubs]
    for name in function_names:
        code = extract_function(script, name) or extract_const(script, name)
        if not code:
            raise AssertionError(f"function {name} not found in the inline script of index.html")
        parts.append(code)
    parts.append(f"(async () => {{\n{scenario}\n}})().catch(e => {{ console.log(JSON.stringify({{error: String(e)}})); }});")
    result = subprocess.run([NODE, "-"], input="\n".join(parts), capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout.strip().splitlines()[-1])
