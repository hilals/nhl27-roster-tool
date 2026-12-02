"""Roster sync source plugins (issue #17).

One module per source (dailyfaceoff, ahl, manual_csv); each exposes a
`base.Source` subclass. `sources()` / `get_source(key)` register them.
The manual_csv module (issue #22) registers one offline source per league
that has no acceptable automated feed: the user maintains a plain-text
rosters file per league, parsed by the shared AHL parser.
"""
from . import ahl, dailyfaceoff, manual_csv
from . import base  # noqa: F401  re-exported: `from sources import base`

# registration: key -> Source class (see base.Source.key); the manual
# league files (issue #22) are the SOURCES dict in manual_csv.py
REGISTRY = {cls.key: cls for cls in (dailyfaceoff.DailyFaceoffSource, ahl.AhlSource)}
REGISTRY.update(manual_csv.SOURCES)


def sources():
    """-> {key: Source class} for every registered source."""
    return dict(REGISTRY)


def get_source(key):
    """-> the Source class registered under `key`. KeyError (with the known keys) when unknown."""
    try:
        return REGISTRY[key]
    except KeyError:
        raise KeyError('unknown sync source %r (known: %s)' % (key, ', '.join(sorted(REGISTRY))))

