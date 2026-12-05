#!/usr/bin/env python3
"""repo-xray-lite - a one-screen brief on a codebase you have never seen.

    python3 repo-xray-lite.py /path/to/the/repo

Answers the questions you ask in the first ten minutes: how do I run this, what is big, what
changes constantly, who is the only person who has ever touched it, and is there a credential
committed. It reads files and `git log`. It never imports, installs, runs or uploads anything,
which is what makes it safe to point at a repository you were handed five minutes ago.

One file, no dependencies, Python 3.8 or newer. MIT licensed.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

# Directories that are never the project's own source. Matched as whole names, so "dist",
# "dist-prev" and "build.old" go while "distributed/" and "builder/" stay.
SKIP_DIRS = {
    ".git", ".hg", ".svn", ".venv", "venv", "env", "node_modules", "__pycache__", ".next",
    ".nuxt", ".tox", ".mypy_cache", ".pytest_cache", ".ruff_cache", "site-packages", "vendor",
    "third_party", ".idea", ".vscode", ".gradle", "target", "Pods", ".terraform",
    "bower_components", ".cache", ".parcel-cache", ".serverless",
}
SKIP_DIR_RE = re.compile(r"^(dist|build|out|coverage|generated|__generated__|\.cache|\.output|"
                         r"htmlcov|__snapshots__|bundle|bundles)([-_.][\w-]*)?$", re.I)
HASHED_ASSET = re.compile(r"-[A-Za-z0-9_]{8,}\.(js|css|mjs)$")
SKIP_SUFFIX = {
    ".min.js", ".min.css", ".map", ".lock", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico",
    ".svg", ".pdf", ".zip", ".gz", ".tar", ".whl", ".so", ".dylib", ".dll", ".exe", ".bin",
    ".mp4", ".mp3", ".wav", ".woff", ".woff2", ".ttf", ".otf", ".eot", ".pyc", ".class", ".jar",
}
LANGS = {
    ".py": "Python", ".pyi": "Python", ".js": "JavaScript", ".jsx": "JavaScript",
    ".mjs": "JavaScript", ".cjs": "JavaScript", ".ts": "TypeScript", ".tsx": "TypeScript",
    ".rs": "Rust", ".go": "Go", ".java": "Java", ".kt": "Kotlin", ".rb": "Ruby", ".php": "PHP",
    ".cs": "C#", ".c": "C", ".h": "C", ".cc": "C++", ".cpp": "C++", ".hpp": "C++", ".m": "ObjC",
    ".swift": "Swift", ".scala": "Scala", ".ex": "Elixir", ".exs": "Elixir", ".erl": "Erlang",
    ".sh": "Shell", ".bash": "Shell", ".ps1": "PowerShell", ".sql": "SQL", ".html": "HTML",
    ".css": "CSS", ".scss": "CSS", ".less": "CSS", ".vue": "Vue", ".svelte": "Svelte",
    ".yml": "Config", ".yaml": "Config", ".toml": "Config", ".json": "Config", ".ini": "Config",
    ".cfg": "Config", ".md": "Docs", ".rst": "Docs", ".txt": "Docs", ".tf": "Terraform",
    ".gradle": "Gradle", ".r": "R", ".lua": "Lua", ".dart": "Dart", ".hs": "Haskell",
    ".clj": "Clojure", ".pl": "Perl", ".proto": "Protobuf",
}
CODE_LANGS = {
    "Python", "JavaScript", "TypeScript", "Rust", "Go", "Java", "Kotlin", "Ruby", "PHP", "C#",
    "C", "C++", "ObjC", "Swift", "Scala", "Elixir", "Erlang", "Vue", "Svelte", "Dart", "Haskell",
    "Clojure", "Perl", "Lua", "R",
}
TEST_HINTS = re.compile(r"(^|/)(tests?|spec|specs|__tests__|e2e|testing)(/|$)"
                        r"|(^|/)(test_[^/]+|[^/]+_test|[^/]+\.test|[^/]+\.spec)\.[a-z]+$")
FIXTURE_PATH = re.compile(r"(^|/)(tests?|spec|specs|__tests__|fixtures?|testdata|examples?|"
                          r"samples?|mocks?|e2e)(/|$)", re.I)
SECRET_PATTERNS = [
    ("AWS access key", re.compile(r"\b(AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("private key block", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |PGP )?PRIVATE KEY-----")),
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b")),
    ("Slack token", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}\b")),
    ("Stripe secret key", re.compile(r"\bsk_live_[A-Za-z0-9]{16,}\b")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("OpenAI-style key", re.compile(r"\bsk-[A-Za-z0-9]{32,}\b")),
    ("Anthropic key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{24,}\b")),
    ("JSON web token",
     re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b")),
    ("password in code",
     re.compile(r"""(?i)\b(password|passwd|secret|api_key|apikey|token)\s*[=:]\s*["'][^"'\s]{8,}["']""")),
]
PLACEHOLDER = re.compile(r"(?i)(example|changeme|your[-_ ]?|placeholder|dummy|xxx+|<[^>]+>|\$\{|\.\.\.)")
TODO_RE = re.compile(r"(?:#|//|/\*|<!--|--)\s*(TODO|FIXME|HACK|XXX|BUG)\b[:\s]*(.{0,90})")
OFFLINE = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_ASKPASS="", GCM_INTERACTIVE="never")


def git(root: Path, *args, timeout=60):
    try:
        p = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True,
                           timeout=timeout, env=OFFLINE, errors="replace")
        return p.stdout if p.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def is_partial_clone(root: Path) -> bool:
    """A --filter=blob:none clone has no file contents until something asks for them.

    `git log --numstat` is exactly such a request, so on a partial clone it silently starts
    downloading every missing blob in the history. One run took over two minutes before being
    killed. A tool that promises to only read your repository has to notice and decline.
    """
    out = git(root, "config", "--get-all", "remote.origin.promisor") or ""
    if "true" in out:
        return True
    return "blob:none" in (git(root, "config", "--get-all", "remote.origin.partialclonefilter") or "")


def skip(rel: str) -> bool:
    parts = rel.split("/")
    if any(p in SKIP_DIRS or SKIP_DIR_RE.match(p) for p in parts[:-1]):
        return True
    name = parts[-1]
    return (any(name.endswith(s) for s in SKIP_SUFFIX) or bool(HASHED_ASSET.search(name))
            or name.startswith("."))


def tracked(root: Path):
    """The files git knows about, or None if this is not a git checkout.

    Walking the directory instead is slower and wrong: on one real repository it found 538,656
    generated files and took 74 seconds. Asking git takes two hundredths of a second, and
    .gitignore is honoured for free because git already did that work.
    """
    out = git(root, "ls-files", "-z")
    if out is None:
        return None
    return [r for r in out.split("\0") if r]


def walked(root: Path):
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames
                       if d not in SKIP_DIRS and not SKIP_DIR_RE.match(d) and not d.startswith(".")]
        for fn in filenames:
            rel = str(Path(dirpath, fn).relative_to(root)).replace(os.sep, "/")
            out.append(rel)
    return out


class File:
    __slots__ = ("rel", "path", "lang", "lines", "is_test")

    def __init__(self, rel, path, lang, lines, is_test):
        self.rel, self.path, self.lang, self.lines, self.is_test = rel, path, lang, lines, is_test


def scan(root: Path):
    rels = tracked(root)
    from_git = rels is not None
    if rels is None:
        rels = walked(root)
    files, unreadable = [], 0
    for rel in rels:
        if skip(rel):
            continue
        p = root / rel
        lang = LANGS.get(p.suffix.lower())
        if lang is None and p.name in ("Dockerfile", "Makefile", "justfile"):
            lang = "Config"
        if lang is None:
            continue
        try:
            if p.stat().st_size > 2_000_000:
                continue
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            unreadable += 1
            continue
        files.append(File(rel, p, lang, text.count("\n") + 1, bool(TEST_HINTS.search(rel))))
    return files, from_git, unreadable


def how_to_run(root: Path, files):
    found = []

    def add(kind, where, what):
        found.append((kind, where, what))

    roots = [root]
    for child in sorted(p for p in root.iterdir() if p.is_dir()):
        if child.name in SKIP_DIRS or child.name.startswith("."):
            continue
        if any((child / n).exists() for n in ("pyproject.toml", "package.json", "go.mod",
                                              "Cargo.toml", "Makefile", "Dockerfile")):
            roots.append(child)
    for r in roots:
        prefix = "" if r == root else f"{r.name}/"
        cd = f"cd {prefix.rstrip('/')} && " if prefix else ""
        pkg = r / "package.json"
        if pkg.exists():
            try:
                data = json.loads(pkg.read_text(encoding="utf-8", errors="replace") or "{}")
            except json.JSONDecodeError:
                data = {}
            for name, cmd in list((data.get("scripts") or {}).items())[:14]:
                add("npm script", f"{prefix}package.json", f"{cd}npm run {name}   # {str(cmd)[:56]}")
        pj = r / "pyproject.toml"
        if pj.exists():
            text = pj.read_text(encoding="utf-8", errors="replace")
            m = re.search(r"^\[project\.scripts\](.*?)(?=^\[|\Z)", text, re.S | re.M)
            for line in (m.group(1).splitlines() if m else []):
                mm = re.match(r'^\s*([\w.-]+)\s*=\s*"(.+?)"', line)
                if mm:
                    add("console script", f"{prefix}pyproject.toml",
                        f"{mm.group(1)}  ->  {mm.group(2)}")
        for name in ("Makefile", "makefile", "justfile", "Justfile"):
            mk = r / name
            if mk.exists():
                tool = "make" if name.lower() == "makefile" else "just"
                seen = 0
                for line in mk.read_text(encoding="utf-8", errors="replace").splitlines():
                    m = re.match(r"^([a-zA-Z][\w.-]*)\s*:(?!=)", line)
                    if m and m.group(1) != "PHONY" and seen < 12:
                        add(f"{tool} target", f"{prefix}{name}", f"{cd}{tool} {m.group(1)}")
                        seen += 1
        if (r / "go.mod").exists():
            add("go module", f"{prefix}go.mod", f"{cd}go build ./...")
        if (r / "Cargo.toml").exists():
            add("cargo crate", f"{prefix}Cargo.toml", f"{cd}cargo build")
    for df in sorted(root.glob("Dockerfile*")) + sorted(root.glob("*/Dockerfile")):
        text = df.read_text(encoding="utf-8", errors="replace")
        for m in re.finditer(r"^\s*(CMD|ENTRYPOINT)\s+(.+)$", text, re.M):
            add("docker", str(df.relative_to(root)), f"{m.group(1)} {m.group(2).strip()[:70]}")
    for comp in sorted(root.glob("docker-compose*.y*ml")) + sorted(root.glob("compose.y*ml")):
        add("docker compose", str(comp.relative_to(root)), "docker compose up")
    wf = root / ".github" / "workflows"
    if wf.is_dir():
        for y in sorted(wf.glob("*.y*ml"))[:8]:
            text = y.read_text(encoding="utf-8", errors="replace")
            shown = 0
            for m in re.finditer(r"^\s*run:\s*\|?\s*(.+)$", text, re.M):
                cmd = m.group(1).strip()
                # A line full of ${{ ... }} is a template the runner expands, not something you
                # can type, so it is worse than no answer to "how do I run this".
                if "${{" in cmd or "$GITHUB" in cmd:
                    continue
                if shown < 4 and any(k in cmd for k in ("test", "pytest", "lint", "build", "npm",
                                                        "cargo", "go ")):
                    add("CI step", f".github/workflows/{y.name}", cmd[:84])
                    shown += 1
    for f in files:
        if f.lang == "Python" and not f.is_test:
            head = f.path.read_text(encoding="utf-8", errors="replace")[:4000]
            if '__name__ == "__main__"' in head or "__name__ == '__main__'" in head:
                add("runnable script", f.rel, f"python {f.rel}")
    return found


def history(root: Path, files, max_commits: int):
    """Commits and authors per file, from git log. Skipped on a partial clone, see above."""
    rels = {f.rel for f in files}
    commits, authors, last = {}, {}, {}
    if is_partial_clone(root):
        return commits, authors, last, "partial clone: per-file history would download the repo"
    out = git(root, "log", f"-n{max_commits}", "--numstat", "--no-merges",
              "--format=%x01%an%x02%at", timeout=150)
    if out is None:
        return commits, authors, last, "git log unavailable"
    who, when = None, 0
    for line in out.splitlines():
        if line.startswith("\x01"):
            part = line[1:].split("\x02")
            who, when = part[0], int(part[1]) if len(part) > 1 and part[1].isdigit() else 0
            continue
        if not line.strip() or who is None:
            continue
        bits = line.split("\t")
        if len(bits) == 3:
            rel = bits[2]
            if rel in rels:
                commits[rel] = commits.get(rel, 0) + 1
                authors.setdefault(rel, {})
                authors[rel][who] = authors[rel].get(who, 0) + 1
                last[rel] = max(last.get(rel, 0), when)
    return commits, authors, last, None


def secrets(files):
    live, fixture = [], []
    for f in files:
        if f.lang in ("Docs",):
            continue
        try:
            text = f.path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for label, rx in SECRET_PATTERNS:
            m = rx.search(text)
            if not m:
                continue
            frag = m.group(0)
            if PLACEHOLDER.search(frag):
                continue
            line = text[:m.start()].count("\n") + 1
            hit = (f.rel, line, label)
            (fixture if (FIXTURE_PATH.search(f.rel) or f.is_test) else live).append(hit)
            break
    return live, fixture


def todos(files, last):
    out = []
    now = time.time()
    for f in files:
        try:
            text = f.path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for m in TODO_RE.finditer(text):
            age = last.get(f.rel)
            days = int((now - age) / 86400) if age else None
            out.append((f.rel, m.group(1), m.group(2).strip()[:70], days))
    return out


def plural(n, one, many=None):
    return one if n == 1 else (many or one + "s")


def report(root: Path, args):
    t0 = time.time()
    files, from_git, unreadable = scan(root)
    if not files:
        print(f"No source files found in {root}.")
        return 1
    code = [f for f in files if f.lang in CODE_LANGS]
    src = [f for f in code if not f.is_test]
    tests = [f for f in code if f.is_test]
    commits, authors, last, hist_note = history(root, code, args.max_commits)
    runs = how_to_run(root, files)
    live, fixture = secrets(files)
    todo = todos(files, last)

    W = 78
    name = root.resolve().name
    print()
    print(f"  {name}".ljust(W))
    print("  " + "─" * (W - 4))
    kinds = {}
    for f in code:
        kinds[f.lang] = kinds.get(f.lang, 0) + f.lines
    top_langs = sorted(kinds.items(), key=lambda kv: -kv[1])[:4]
    langs = ", ".join(f"{k} {v:,}" for k, v in top_langs)
    print(f"  {len(files):,} {plural(len(files), 'file')} read, nothing executed · "
          f"{sum(f.lines for f in code):,} lines of code")
    print(f"  {langs}")
    print(f"  {len(src):,} source {plural(len(src), 'file')}, {len(tests):,} test "
          f"{plural(len(tests), 'file')}"
          + ("" if from_git else "   (not a git checkout: history findings are skipped)"))

    print()
    print("  HOW DO I RUN IT")
    if runs:
        by_kind = {}
        for kind, where, what in runs:
            by_kind.setdefault(kind, []).append((where, what))
        # Order by what you would actually type first. Sorting by how many of each there are put
        # a wall of CI steps above "cargo build", which is the real answer for a Rust project.
        order = ["npm script", "make target", "just target", "console script", "cargo crate",
                 "go module", "docker compose", "docker", "cli binary", "runnable script",
                 "CI step"]
        for kind in sorted(by_kind, key=lambda k: (order.index(k) if k in order else 50,
                                                   -len(by_kind[k]))):
            items = by_kind[kind]
            print(f"    {kind}  ({items[0][0]})")
            for where, what in items[:8]:
                print(f"      {what}")
            if len(items) > 8:
                print(f"      … and {len(items) - 8} more")
    else:
        print("    Nothing declared: no package scripts, make targets, Dockerfile or CI commands.")

    if commits:
        print()
        print("  WHAT CHANGES CONSTANTLY   (commits × size: where the risk concentrates)")
        ranked = sorted(code, key=lambda f: -(commits.get(f.rel, 0) * f.lines))[:8]
        for f in ranked:
            c = commits.get(f.rel, 0)
            if not c:
                continue
            a = authors.get(f.rel, {})
            who = max(a, key=a.get) if a else "?"
            share = (a.get(who, 0) / sum(a.values())) if a else 0
            solo = "  ← only author" if len(a) == 1 and c > 2 else ""
            print(f"    {c:>4} {plural(c, 'commit')}  {f.lines:>6,} lines  {f.rel[:42]:<42}"
                  f" {who[:14]} {share:.0%}{solo}")
        onlyone = [f.rel for f in code
                   if len(authors.get(f.rel, {})) == 1 and commits.get(f.rel, 0) >= 3]
        if onlyone:
            print(f"    {len(onlyone)} {plural(len(onlyone), 'file')} with three or more commits "
                  f"and exactly one author in the history read.")
    elif hist_note:
        print()
        print(f"  WHAT CHANGES CONSTANTLY\n    Not read — {hist_note}.")

    print()
    print("  COMMITTED CREDENTIALS")
    if live:
        for rel, line, label in live[:8]:
            print(f"    {label}  {rel}:{line}")
        print("    Check each one before you panic, and rotate anything real.")
    else:
        print("    None outside test fixtures.")
    if fixture:
        print(f"    ({len(fixture)} in test fixtures or example data, listed separately because "
              f"they are usually deliberate.)")

    if todo:
        print()
        old = [t for t in todo if t[3] and t[3] > 365]
        print(f"  TODOS   {len(todo)} total"
              + (f", {len(old)} in files untouched for over a year" if old else "")
              + "\n    (the age is how long since that file last changed, not when the note "
                "was written)")
        for rel, tag, text, days in sorted(todo, key=lambda t: -(t[3] or 0))[:5]:
            age = f"{days}d" if days else "?"
            print(f"    {tag:<6} {age:>6}  {rel[:36]:<36} {text[:34]}")

    print()
    print("  " + "─" * (W - 4))
    print(f"  {time.time() - t0:.1f}s. Nothing was imported, installed, executed or uploaded.")
    print()
    print("  What this free version does NOT do: build the import graph. So it cannot tell you")
    print("  which modules your tests never reach, which files are genuinely dead, or which")
    print("  imports are missing from your manifest and will break in CI. That is Repo X-Ray,")
    print("  which also writes one self-contained HTML page you can hand to a client:")
    print("    reports, free, no sign-up   https://alexenabled.github.io/repo-xray-samples/")
    print()
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="A one-screen brief on a codebase you have never seen. Reads files and git "
                    "log; never imports, installs, runs or uploads anything.")
    ap.add_argument("path", nargs="?", default=".", help="the repository (default: here)")
    ap.add_argument("--max-commits", type=int, default=4000,
                    help="how much history to read (default 4000)")
    a = ap.parse_args(argv)
    root = Path(a.path).expanduser()
    if not root.is_dir():
        print(f"not a directory: {root}", file=sys.stderr)
        return 2
    return report(root, a)


if __name__ == "__main__":
    raise SystemExit(main())
