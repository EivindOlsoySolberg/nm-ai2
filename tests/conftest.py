"""Configure pytest paths for the NorgesGruppen Data pipeline."""
from __future__ import annotations

import sys
from pathlib import Path

_NGD_ROOT = Path(__file__).resolve().parents[1] / "NorgesGruppen Data"
_NGD_SCRIPTS = _NGD_ROOT / "scripts"

for _path in (_NGD_ROOT, _NGD_SCRIPTS):
    _path_str = str(_path)
    if _path_str not in sys.path:
        sys.path.insert(0, _path_str)
