from __future__ import annotations

import ctypes
import logging
import os
import re
import sys

from PySide6.QtWidgets import QApplication

from .i18n import _
from .main_window import MainWindow

logger = logging.getLogger(__name__)


def _configure_logging() -> None:
    # MTOOLS_GUI_DEBUG=1 mtools-gui for verbose (DEBUG) output, e.g. the
    # exact pkexec/mtools command lines - handy when diagnosing a failed
    # or crashing DOS-side operation.
    level = logging.DEBUG if os.environ.get("MTOOLS_GUI_DEBUG") else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )


def _uses_xcb() -> bool:
    """True if Qt is about to use its X11 ("xcb") platform plugin."""
    if not sys.platform.startswith("linux"):
        return False
    platform = os.environ.get("QT_QPA_PLATFORM", "")
    if platform:
        return platform.startswith("xcb")  # forced: xcb, or another plugin
    if os.environ.get("WAYLAND_DISPLAY"):
        return False  # a Wayland session: Qt uses its wayland plugin
    return bool(os.environ.get("DISPLAY"))


def _missing_xcb_library() -> str | None:
    """The system library Qt's X11 plugin can't load, or None.

    PySide6's wheels don't ship the X11 libraries the plugin links to
    (libxcb-cursor since Qt 6.5, libxcb-icccm, libxkbcommon-x11...), and
    some desktops don't install all of them by default - on a fresh
    Linux Mint, libxcb-cursor0 is missing. Qt then aborts (core dump)
    with a message that always mentions xcb-cursor, whichever library is
    actually missing. Loading the plugin here, exactly as Qt will, gives
    the real culprit."""
    if not _uses_xcb():
        return None
    from PySide6.QtCore import QLibraryInfo

    plugin = os.path.join(
        QLibraryInfo.path(QLibraryInfo.LibraryPath.PluginsPath), "platforms", "libqxcb.so"
    )
    if not os.path.exists(plugin):
        return None  # nothing to diagnose: let Qt report it
    try:
        ctypes.CDLL(plugin)
    except OSError as exc:
        # "libxcb-cursor.so.0: cannot open shared object file: ..."
        match = re.match(r"\s*([^\s:]+\.so[.\d]*):", str(exc))
        return match.group(1) if match else str(exc)
    return None


def debian_package_for(soname: str) -> str:
    """Debian/Ubuntu/Mint package naming convention for a library:
    libxcb-cursor.so.0 -> libxcb-cursor0, libxkbcommon-x11.so.0 ->
    libxkbcommon-x11-0 (a hyphen when the name already ends in a digit)."""
    base, _sep, version = soname.partition(".so.")
    version = version.split(".")[0]
    if not version:
        return base
    return f"{base}-{version}" if base[-1].isdigit() else f"{base}{version}"


def main() -> int:
    _configure_logging()
    logger.info("Starting mtools_gui")
    missing = _missing_xcb_library()
    if missing:
        # Qt would abort right after, with a misleading message: explain
        # what to install and stop cleanly instead.
        logger.error(
            "%s", _("err_xcb_library_missing", lib=missing, deb=debian_package_for(missing))
        )
        return 1
    app = QApplication(sys.argv)
    app.setApplicationName("mtools_gui")
    app.setOrganizationName("mtools_gui")
    window = MainWindow()
    window.show()
    exit_code = app.exec()
    logger.info("Closing mtools_gui (exit code %s)", exit_code)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
