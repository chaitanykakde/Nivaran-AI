"""Make the parked WhatsApp adapter importable as a top-level ``whatsapp``
package during offline tests, without requiring ``services/adapters`` to be a
package or any install step. ``nivaran_contracts`` is already installed.
"""

from __future__ import annotations

import os
import sys

# .../services/adapters  -- adding it puts the ``whatsapp`` package on sys.path.
_ADAPTERS_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _ADAPTERS_DIR not in sys.path:
    sys.path.insert(0, _ADAPTERS_DIR)
