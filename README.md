# repo-xray-lite

You have just been handed a codebase you do not know. A client's. An acquisition's. The one the
last engineer left behind. One file, no dependencies, no setup:

```
python3 repo-xray-lite.py ~/work/their-codebase
```

It answers what you ask in the first ten minutes: how do I run this, what is big, what changes
constantly, who is the only person who has ever touched it, and is there a credential committed.

**It never imports, installs, runs or uploads anything.** It reads files and `git log`. That is
what makes it safe to point at a repository you have not yet decided to trust.

## Real output — `psf/requests`, unedited

```
  requests
  ──────────────────────────────────────────────────────────────────────────
  90 files read, nothing executed · 12,069 lines of code
  Python 12,069
  22 source files, 15 test files

  HOW DO I RUN IT
    make target  (Makefile)
      make init
      make test
      make ci
      make test-readme
      make coverage
      make publish
      make docs
      cd docs && make help
      … and 11 more
    runnable script  (src/requests/certs.py)
      python src/requests/certs.py
    CI step  (.github/workflows/publish.yml)
      python -m pip install build==1.4.0

  WHAT CHANGES CONSTANTLY   (commits × size: where the risk concentrates)
     252 commits   3,095 lines  tests/test_requests.py                     Nate Prewitt 18%
      70 commits   1,014 lines  tests/test_utils.py                        Nate Prewitt 26%
      18 commits   1,156 lines  src/requests/utils.py                      Nate Prewitt 61%
      17 commits   1,185 lines  src/requests/models.py                     Nate Prewitt 41%
      17 commits     749 lines  src/requests/adapters.py                   Nate Prewitt 47%
      31 commits     386 lines  docs/conf.py                               Kenneth Reitz 48%
      25 commits     429 lines  tests/test_lowlevel.py                     Nate Prewitt 44%
      10 commits     921 lines  src/requests/sessions.py                   Nate Prewitt 50%
    1 file with three or more commits and exactly one author in the history read.

  COMMITTED CREDENTIALS
    None outside test fixtures.

  TODOS   11 total
    (the age is how long since that file last changed, not when the note was written)
    TODO     307d  tests/test_testserver.py             figure out why this sometimes fail
    TODO     214d  src/requests/hooks.py                response is the only one
    XXX      206d  tests/test_utils.py                  unsure whether this is reasonable
    TODO     178d  src/requests/adapters.py             Remove this in 3.0.0: see #2811
    XXX      178d  src/requests/auth.py                 not implemented yet

  ──────────────────────────────────────────────────────────────────────────
```

That took under a second.

## Why it is fast, and why that matters

It asks `git ls-files` instead of walking the directory. On one real repository, walking found
**538,656 files and took 74 seconds**, because a test suite generates fixtures into the tree. Git
already knows which files are the project's, and honours `.gitignore` for free.

It also detects a `--filter=blob:none` partial clone and declines to read per-file history there.
`git log --numstat` needs file contents, so on a partial clone git quietly starts downloading every
missing blob in the history — one run went past two minutes before being killed. A tool that
claims to only read your repository should notice that rather than do it.

## What it will not tell you

No import graph. So it cannot answer:

- which modules your tests never reach, directly or indirectly
- which files are genuinely dead rather than merely unreferenced
- which imports are in no manifest and will break in CI but work on your machine

Those are the hard ones, because getting them right is almost entirely about **not** being
confidently wrong. The full version does them, and this write-up is the record of every false
finding it gave while getting there, on named repositories:

**[Fifteen ways a static analyser lies to you](https://alexenabled.github.io/repo-xray-samples/why-dead-code-tools-lie.html)**

A taste: Rust block comments nest, so a doc comment documenting the glob `src/**/*.rs` — whose
`/*` and `*/` balance out — ended the comment early, hid 354 lines of `lib.rs`, and reported three
live modules as dead code. Go's block comments do not nest, so that is two rules, not one.

The full version also writes a self-contained HTML page instead of terminal text, so it can go
straight to a client, with `--anonymise` and `--label` to keep names and local paths out of it.

- **See five real reports, free, no sign-up:** https://alexenabled.github.io/repo-xray-samples/
- **Repo X-Ray, $39:** https://appenable.gumroad.com/l/repo-xray

## Install

There is nothing to install. Download the one file and run it:

```
curl -O https://raw.githubusercontent.com/AlexEnabled/repo-xray-lite/master/repo-xray-lite.py
python3 repo-xray-lite.py /path/to/repo
```

Python 3.8 or newer. `git` is optional — without it you still get the inventory and the
how-do-I-run-it findings, and the output says history was skipped.

```
--max-commits N   how much history to read (default 4000)
```

## Reading the output without being misled

A static reader produces confident, checkable claims, and a quarter of them are wrong. The eleven
structural reasons that happens — with real numbers from netbox, immich, outline and documenso —
are catalogued here:
**[Why your code-analysis tool is lying to you](https://github.com/AlexEnabled/codebase-takeover-kit)**.

Worth reading before you put any tool's output in front of a client.

## Licence

MIT. Use it at work, in client engagements, inside other tools, anywhere.

---

## More measured work

Everything here comes out of the same habit: measure it, then say what the measurement does
*not* support.

- **[Which Claude Code token fixes actually save money](https://alexenabled.github.io/claude-code-token-costs/token-savings-measured.html)** —
  fifteen configurations measured one change at a time. `--allowedTools ""` saves exactly zero
  tokens, the narrowing form makes your prompt 1,563 tokens *bigger*, and model choice beat every
  trim by 23x.
- **[The "wasted tokens" number everyone quotes is about 16x too high](https://alexenabled.github.io/claude-code-token-costs/)** —
  34,434 real requests, and why pricing removable tokens at the input rate overstates so badly.
- **[Your headless Claude Code evals are probably not reading CLAUDE.md](https://alexenabled.github.io/claude-code-token-costs/headless-claude-md.html)** —
  a rule obeyed 3/3 one way and 0/3 the other.


## Also measured

Four write-ups, all free, all from runs that are recorded rather than recalled:

- [Where 34,434 real Claude Code requests' tokens actually went](https://alexenabled.github.io/claude-code-token-costs/) — the "wasted tokens" figure everyone quotes is about 16x too high.
- [Which token fixes actually save money](https://alexenabled.github.io/claude-code-token-costs/token-savings-measured.html) — `--allowedTools ""` saves exactly zero; model choice beat every trim by 23x.
- [Your headless evals are probably not reading CLAUDE.md]( https://alexenabled.github.io/claude-code-token-costs/headless-claude-md.html) — a rule obeyed 3/3 injected properly and 0/3 sitting in `CLAUDE.md`.
- [When Claude Code subagents actually pay for themselves](https://alexenabled.github.io/claude-code-token-costs/subagent-economics.html) — splitting the work costs 1.97x as much at 1,668 lines and is 4.3x cheaper at 10,328; on a sparse audit it takes precision from 1.000 to 0.714.

The tools behind them are at [appenable.gumroad.com](https://appenable.gumroad.com).
