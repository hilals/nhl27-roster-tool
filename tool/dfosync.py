"""Backward-compatibility shim for tool/sources/dailyfaceoff.py (issue #17)."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from sources.dailyfaceoff import *
