#!/usr/bin/env python3
"""File map and function call index for every XayaUI addon folder (REQUEST-LOG SD-135; Xaya's CODE rule: "Every codebase should have a
maintained and well-documented filemap and function call index that can be reviewed both by Claude and by Xaya as a quick
"cheat-sheet."").

What it writes (generated, never hand-edited; regenerate with `python3 tests/file_map.py --write`):
  docs/design/FILE-MAP.md    every addon folder in load order: its .toc fields, then each file it loads, with its line count and the
                             one-line purpose taken from the file's own header comment (so the purpose lives with the code)
  docs/design/CALL-INDEX.md  every function each file defines, with its line, and for shared functions the other files that call them

How functions are found (stated limits, not hidden): a definition is a line that starts (after spaces) with `function NAME(` /
`local function NAME(` / `NAME = function(` (NAME may be dotted or use ':'). Functions written inline as table fields or passed as
arguments are not listed: they have no name to look up. Callers are found by text search over the other files of all six addons:
  - `ns.Name` / `XayaUI_NS.Name` functions: every file that mentions `ns.Name` or `XayaUI_NS.Name` (exact);
  - `Tbl.Name` / `Tbl:Name` functions: files that mention `Tbl.Name` or `Tbl:Name` with the same table name (another file may hold the
    table under a different local name; those calls are not seen);
  - local functions and methods on prototypes: callers are not listed (locals are used only inside their file).
The check (tests/file_map_run.py) fails when the committed docs differ from what this script generates, so a file or function added
without regenerating the docs fails the suite.
"""
import os, re, subprocess, sys
from collections import defaultdict

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
FOLDERS = ["XayaUI", "XayaUI_Rules", "XayaUI_Options", "XayaUI_Debug", "XayaUI_Bonus", "XayaUI_Bonus_StatCalculator"]
MAP_PATH = "docs/design/FILE-MAP.md"
INDEX_PATH = "docs/design/CALL-INDEX.md"
TOC_FIELDS = ("Title", "Notes", "Version", "Dependencies", "RequiredDeps", "OptionalDeps", "LoadOnDemand", "SavedVariables",
              "SavedVariablesPerCharacter")

DEF_RE = re.compile(r"^\s*(?:(local)\s+)?function\s+([A-Za-z_][A-Za-z0-9_]*(?:[.:][A-Za-z_][A-Za-z0-9_]*)*)\s*\(")
ASSIGN_RE = re.compile(r"^\s*(?:(local)\s+)?([A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*)\s*=\s*function\s*\(")


def git_files():
    """Tracked files only (V7: what a clean install has). Fails loudly outside a git checkout."""
    try:
        out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError) as e:
        raise SystemExit("MISSING INPUT: git ls-files failed (%s)" % e)
    files = [l for l in out.splitlines() if l]
    if not files:
        raise SystemExit("MISSING INPUT: git ls-files returned nothing")
    return set(files)


def is_lib(path):
    return "/Libs/" in path or path.startswith("Libs/")


def read(path):
    with open(os.path.join(ROOT, path), encoding="utf-8", errors="replace") as f:
        return f.read()


def toc_info(folder, tracked):
    toc = "%s/%s.toc" % (folder, folder)
    if toc not in tracked:
        raise SystemExit("MISSING INPUT: %s is not tracked" % toc)
    fields, entries = {}, []
    for raw in read(toc).splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("##"):
            m = re.match(r"##\s*([^:]+):\s*(.*)", line)
            if m and m.group(1).strip() in TOC_FIELDS:
                fields[m.group(1).strip()] = m.group(2).strip()
            continue
        if line.startswith("#"):
            continue
        entries.append("%s/%s" % (folder, line.replace("\\", "/")))
    return toc, fields, entries


def purpose(text, path):
    """The first sentence-like line of the file's header comment, with a leading '<file name> :' removed."""
    base = os.path.basename(path)
    lines = text.splitlines()[:40]
    for k, raw in enumerate(lines):
        s = raw.strip()
        # a header sentence often wraps: join the next comment lines until the sentence ends (or 160 characters)
        j = k + 1
        while s.startswith("--") and not re.search(r"[.!?]\s*$", s) and len(s) < 200 and j < len(lines):
            nxt = lines[j].strip()
            if not nxt.startswith("--") or set(nxt.lstrip("-").strip()) <= set("-=*"):
                break
            s = s + " " + nxt.lstrip("-").strip()
            j += 1
        if not s.startswith("--"):
            if s:
                break
            continue
        s = s.lstrip("-").strip()
        if not s or set(s) <= set("-=*"):
            continue
        named = re.match(r"^(?:XayaUI:\s*)?[\w/\\.-]*%s\s*" % re.escape(base), s)
        if named:
            s = s[named.end():]
            if s.startswith("("):   # "(XayaUI 0.6.85): ..." / "(was GameMenu.lua; renamed ...) : ..." -- drop the version note
                depth, cut = 0, None
                for i, ch in enumerate(s):
                    depth += (ch == "(") - (ch == ")")
                    if depth == 0:
                        cut = i + 1
                        break
                s = s[cut:] if cut else s
        s = s.lstrip(" :").strip()
        if s:
            return (s[:157] + "...") if len(s) > 160 else s
    return "(no header comment)"


def functions(text):
    out = []
    for n, raw in enumerate(text.splitlines(), 1):
        m = DEF_RE.match(raw) or ASSIGN_RE.match(raw)
        if m:
            out.append((n, m.group(2), bool(m.group(1))))
    return out


def build():
    tracked = git_files()
    addon_lua = sorted(p for p in tracked if p.endswith(".lua") and not is_lib(p) and p.split("/")[0] in FOLDERS)
    texts = {p: read(p) for p in addon_lua}
    defs = {p: functions(texts[p]) for p in addon_lua}
    # One pass per file: every "Tbl.Name" / "Tbl:Name" it mentions (XayaUI_NS counts as ns). Lookups are then set membership,
    # instead of one regex search per function per file.
    ref_re = re.compile(r"(?=\b([A-Za-z_][A-Za-z0-9_]*)[.:]([A-Za-z_][A-Za-z0-9_]*)\b)")   # lookahead: "ns.Compat.Send" gives both pairs
    mentions = {}
    for p in addon_lua:
        refs = set()
        for tbl, fn in ref_re.findall(texts[p]):
            refs.add(("ns" if tbl == "XayaUI_NS" else tbl, fn))
        mentions[p] = refs
    users = defaultdict(set)
    for p, refs in mentions.items():
        for r in refs:
            users[r].add(p)

    def callers(path, name, is_local):
        if is_local or ":" in name or "." not in name:
            return None
        parts = name.split(".")
        key = (parts[0], parts[1]) if len(parts) == 2 else (parts[-2], parts[-1])
        return sorted(q for q in users.get(key, ()) if q != path)

    # FILE-MAP.md
    m = ["# XayaUI file map", "",
         "Generated by `python3 tests/file_map.py --write` (REQUEST-LOG SD-135). Do not edit by hand: change the file's own header",
         "comment, then regenerate. `tests/file_map_run.py` fails when this file is out of date.", "",
         "Each addon is listed in the order the game loads it; inside an addon, files appear in .toc order. Line counts are physical",
         "lines. Third-party libraries (Libs/) are listed by entry only.", ""]
    listed = set()
    total_lines = 0
    for folder in FOLDERS:
        toc, fields, entries = toc_info(folder, tracked)
        m.append("## %s" % folder)
        m.append("")
        for k in TOC_FIELDS:
            if k in fields:
                m.append("- %s: %s" % (k, fields[k]))
        m.append("")
        m.append("| # | File | Lines | Purpose |")
        m.append("|---|---|---|---|")
        i = 0
        for e in entries:
            i += 1
            if is_lib(e):
                m.append("| %d | %s | | third-party library |" % (i, e))
                continue
            if e not in tracked:
                m.append("| %d | %s | | MISSING: listed in %s but not in the repository |" % (i, e, toc))
                continue
            if e.endswith(".lua"):
                n = texts[e].count("\n") + (0 if texts[e].endswith("\n") else 1)
                total_lines += n
                listed.add(e)
                m.append("| %d | %s | %d | %s |" % (i, e, n, purpose(texts[e], e).replace("|", "\\|")))
            else:
                m.append("| %d | %s | | %s |" % (i, e, "XML" if e.endswith(".xml") else "other"))
        unlisted = [p for p in addon_lua if p.startswith(folder + "/") and p not in listed]
        if unlisted:
            m.append("")
            m.append("Files in this folder that the .toc does not load (loaded by another file, or not loaded at all):")
            m.append("")
            for p in unlisted:
                n = texts[p].count("\n") + (0 if texts[p].endswith("\n") else 1)
                total_lines += n
                m.append("- %s (%d lines): %s" % (p, n, purpose(texts[p], p)))
        m.append("")
    m.append("Total: %d hand-written Lua files, %d lines." % (len(addon_lua), total_lines))
    m.append("")

    # CALL-INDEX.md
    c = ["# XayaUI function call index", "",
         "Generated by `python3 tests/file_map.py --write` (REQUEST-LOG SD-135). Do not edit by hand. `tests/file_map_run.py` fails",
         "when this file is out of date.", "",
         "Per file: every named function with its line. `local` = used only inside that file. For shared functions (`ns.Name`,",
         "`Tbl.Name`) the files that call them are listed; how callers are found and what is missed is written at the top of",
         "tests/file_map.py.", ""]
    nfun = 0
    for folder in FOLDERS:
        c.append("## %s" % folder)
        c.append("")
        for p in [x for x in addon_lua if x.startswith(folder + "/")]:
            fs = defs[p]
            c.append("### %s (%d functions)" % (p, len(fs)))
            c.append("")
            for (line, name, is_local) in fs:
                nfun += 1
                who = callers(p, name, is_local)
                tag = "local " if is_local else ""
                if who is None:
                    c.append("- %d `%s%s`" % (line, tag, name))
                elif who:
                    c.append("- %d `%s` called from: %s" % (line, name, ", ".join(who)))
                else:
                    c.append("- %d `%s` (no caller in other files)" % (line, name))
            c.append("")
    c.append("Total: %d functions in %d files." % (nfun, len(addon_lua)))
    c.append("")
    return "\n".join(m), "\n".join(c), len(addon_lua), nfun


if __name__ == "__main__":
    fm, ci, nfiles, nfun = build()
    if "--write" in sys.argv:
        for path, body in ((MAP_PATH, fm), (INDEX_PATH, ci)):
            with open(os.path.join(ROOT, path), "w", encoding="utf-8") as f:
                f.write(body)
        print("wrote %s and %s: %d files, %d functions" % (MAP_PATH, INDEX_PATH, nfiles, nfun))
    else:
        print("%d files, %d functions (use --write to update the docs)" % (nfiles, nfun))
