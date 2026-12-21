# SPDX-License-Identifier: AGPL-3.0-or-later
"""The Kaleta app with one more path: a ported page that is the SPA shell alone.

Production does not have it, so ``test_spa_shell.py`` starts this instead of
``kaleta``. Everything else is the real app. The first argument is the folder
of the frontend build.
"""

from __future__ import annotations

import sys
from pathlib import Path

from kaleta import spa
from kaleta.main import main

SHELL_PATH = "/spa-shell-test"

if __name__ in {"__main__", "__mp_main__"}:
    spa.PORTED_PATHS = (*spa.PORTED_PATHS, SHELL_PATH)
    spa.BUILD_DIR = Path(sys.argv[1])
    main()
