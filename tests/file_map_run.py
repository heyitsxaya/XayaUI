#!/usr/bin/env python3
"""The file map and call index are current (REQUEST-LOG SD-135: "a test that fails when a file or function is added without being
listed"). Regenerates both documents in memory with tests/file_map.py and compares them with the committed ones, line by line; every
difference is printed. Fix: `python3 tests/file_map.py --write`, then commit the two docs with the code change.
Also checks the generator itself: every hand-written Lua file of the six addons appears in the map, and the function count in the
index equals the number of definitions found. Run from anywhere: python3 tests/file_map_run.py"""
import difflib, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import file_map as FM

checks, fails = 0, 0


def check(ok, what):
    global checks, fails
    checks += 1
    if not ok:
        fails += 1
        print("FAIL: " + what)


fm, ci, nfiles, nfun = FM.build()
for path, body in ((FM.MAP_PATH, fm), (FM.INDEX_PATH, ci)):
    full = os.path.join(FM.ROOT, path)
    if not os.path.isfile(full):
        print("MISSING INPUT: %s (run python3 tests/file_map.py --write)" % path)
        check(False, "%s exists" % path)
        continue
    with open(full, encoding="utf-8") as f:
        have = f.read()
    diff = list(difflib.unified_diff(have.splitlines(), body.splitlines(), path + " (committed)", path + " (generated)", n=0,
                                     lineterm=""))
    for line in diff[:60]:
        print("  " + line)
    if len(diff) > 60:
        print("  ... %d more diff lines" % (len(diff) - 60))
    check(not diff, "%s matches the code (regenerate with: python3 tests/file_map.py --write)" % path)

tracked = FM.git_files()
lua = [p for p in tracked if p.endswith(".lua") and not FM.is_lib(p) and p.split("/")[0] in FM.FOLDERS]
for p in sorted(lua):
    check(("| %s |" % p) in fm or ("- %s (" % p) in fm, "%s is listed in the file map" % p)
check(nfiles == len(lua) and nfiles > 0, "file count %d equals the tracked addon Lua files %d" % (nfiles, len(lua)))
check(nfun > 0 and ci.count("\n- ") == nfun, "function lines in the index (%d) equal the definitions found (%d)" % (ci.count("\n- "), nfun))

print("file map: %d checks, %d files, %d functions; FAILS: %d" % (checks, nfiles, nfun, fails))
sys.exit(1 if fails else 0)
