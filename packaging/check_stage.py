#!/usr/bin/env python3
"""Run the #05 data-hygiene denylist against an arbitrary directory tree.

The packaging build (packaging/build_windows.ps1) stages the distribution in a
folder that is not a git repo, so the repo check's `git ls-files` cannot be
used there - instead, walk the tree and check every path. The denylist
patterns always apply to everything; the 5 MB size cap can be waived for a
prefix (the build passes `python/`: the bundled CPython interpreter ships a
>5 MB DLL, which is fine).

Runnable manually against any folder:
  python packaging/check_stage.py <dir> [size-exempt-prefix ...]
Exit code 1 if any denylisted file or an (unexempted) over-5 MB file is present.
"""
import os
import sys


def check_dir(stage, size_exempt_prefixes=()):
    """Hygiene violations (path, reason) for everything under `stage`.

    `size_exempt_prefixes` (forward-slash prefixes like 'python/') waive the
    5 MB cap only - denylist patterns are never waived.
    """
    here = os.path.dirname(os.path.abspath(__file__))
    sys.path.insert(0, os.path.join(os.path.dirname(here), 'scripts'))
    from check_data_hygiene import find_violations
    paths = []
    for dp, _dn, fn in os.walk(stage):
        for f in fn:
            paths.append(os.path.relpath(os.path.join(dp, f), stage).replace('\\', '/'))
    v = find_violations(paths, repo_root=stage)
    if size_exempt_prefixes:
        v = [(p, r) for p, r in v
             if not (r.startswith('File size') and any(p == e or p.startswith(e) for e in size_exempt_prefixes))]
    return v


def main():
    args = sys.argv[1:]
    stage = os.path.abspath(args[0]) if args else '.'
    exempt = tuple(a.replace('\\', '/') for a in args[1:])
    v = check_dir(stage, exempt)
    if v:
        print('DATA HYGIENE VIOLATION - denylisted or oversized files found:', file=sys.stderr)
        for p, r in v:
            print('  - %s: %s' % (p, r), file=sys.stderr)
        return 1
    note = (' (the 5 MB cap was waived for: ' + ', '.join(exempt) + ')') if exempt else ', none over 5 MB'
    print('Stage hygiene check passed: no denylisted files' + note + '.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
