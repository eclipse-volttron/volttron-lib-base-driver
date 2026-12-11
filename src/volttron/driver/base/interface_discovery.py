# -*- coding: utf-8 -*- {{{
# ===----------------------------------------------------------------------===
#
#                 Installable Component of Eclipse VOLTTRON
#
# ===----------------------------------------------------------------------===
#
# Copyright 2026 Battelle Memorial Institute
#
# Licensed under the Apache License, Version 2.0 (the "License"); you may not
# use this file except in compliance with the License. You may obtain a copy
# of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS, WITHOUT
# WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied. See the
# License for the specific language governing permissions and limitations
# under the License.
#
# ===----------------------------------------------------------------------===
# }}}
"""Find driver interfaces installed while the process runs.

``volttron.driver.interfaces`` is a namespace package: Python computes its ``__path__`` from ``sys.path`` once, and
recomputes it only when ``sys.path`` changes or ``importlib.invalidate_caches()`` is called. An interface library
installed into a site directory that had no ``volttron/driver/interfaces`` yet, or installed editable (a ``.pth``
file, which Python reads only at start-up), is therefore invisible to a running driver. :func:`refresh_interfaces`
makes it visible.

It reads only the ``.pth`` files that appeared after this module loaded, and reads them as text: comments and
``import`` lines are skipped, so no code runs, and a path is added to ``sys.path`` only if it is a directory holding
``volttron/driver/interfaces``. Modules already imported are not touched, so upgrading an interface that is in use
still needs a restart; so does an editable install whose ``.pth`` file uses an ``import`` line.
"""
from __future__ import annotations

import importlib
import logging
import site
import sys
import sysconfig
from pathlib import Path

__all__ = ["refresh_interfaces"]

_log = logging.getLogger(__name__)
INTERFACES = Path("volttron", "driver", "interfaces")


def _site_dirs() -> list[Path]:
    """The directories Python reads ``.pth`` files from: the environment's site directories and the user's."""
    paths = sysconfig.get_paths()
    dirs = [paths["purelib"], paths["platlib"]]
    if site.ENABLE_USER_SITE:
        dirs.append(site.getusersitepackages())
    return [d for d in dict.fromkeys(Path(d) for d in dirs) if d.is_dir()]


def _pth_files() -> set[Path]:
    return {pth for d in _site_dirs() for pth in d.glob("*.pth")}


_seen: set[Path] = _pth_files()        # read by Python when the process started


def _interface_paths(pth: Path) -> list[str]:
    """The directories in a ``.pth`` file that hold driver interfaces. Never executes the file's ``import`` lines."""
    try:
        lines = pth.read_text().splitlines()
    except (OSError, UnicodeDecodeError) as e:
        _log.warning(f"Could not read {pth}: {e}")
        return []
    found = []
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or line.startswith(("import ", "import\t")):
            continue
        path = Path(line) if Path(line).is_absolute() else pth.parent / line
        if (path / INTERFACES).is_dir():
            found.append(str(path))
    return found


def refresh_interfaces() -> list[str]:
    """Make interface libraries installed since start-up importable. Returns the directories added to ``sys.path``."""
    added = []
    for pth in sorted(_pth_files() - _seen):
        _seen.add(pth)
        for path in _interface_paths(pth):
            if path not in sys.path:
                sys.path.append(path)
                added.append(path)
                _log.info(f"Driver interfaces found in {path} (from {pth.name}).")
    importlib.invalidate_caches()
    return added
