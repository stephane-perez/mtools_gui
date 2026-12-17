"""Qt aborts under X11 when a system library its xcb plugin links to is
missing (libxcb-cursor since Qt 6.5, missing on a fresh Linux Mint), with
a message that always blames xcb-cursor. app._missing_xcb_library loads
the plugin beforehand to name the real missing library, so the app can
say what to install and exit cleanly instead of dumping core."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from mtools_gui import app


@pytest.fixture
def x11(monkeypatch):
    monkeypatch.setattr(app.sys, "platform", "linux")
    monkeypatch.delenv("QT_QPA_PLATFORM", raising=False)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    monkeypatch.setenv("DISPLAY", ":0")


def _cdll_failing_with(message):
    def fake(path):
        raise OSError(message)

    return fake


def test_names_the_missing_library(x11, monkeypatch):
    monkeypatch.setattr(
        app.ctypes,
        "CDLL",
        _cdll_failing_with("libxcb-cursor.so.0: cannot open shared object file: No such file or directory"),
    )
    assert app._missing_xcb_library() == "libxcb-cursor.so.0"


def test_nothing_missing_when_the_plugin_loads(x11, monkeypatch):
    monkeypatch.setattr(app.ctypes, "CDLL", lambda path: object())
    assert app._missing_xcb_library() is None


@pytest.mark.parametrize(
    "env",
    [
        {"WAYLAND_DISPLAY": "wayland-0"},  # Wayland session
        {"QT_QPA_PLATFORM": "offscreen"},  # another plugin forced
        {"QT_QPA_PLATFORM": "wayland"},
    ],
)
def test_not_checked_when_xcb_isnt_used(x11, monkeypatch, env):
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setattr(app.ctypes, "CDLL", _cdll_failing_with("libx.so.1: nope"))
    assert app._missing_xcb_library() is None


def test_not_checked_without_any_display(x11, monkeypatch):
    monkeypatch.delenv("DISPLAY")
    assert app._uses_xcb() is False


def test_forced_xcb_is_checked(x11, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "xcb")
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    assert app._uses_xcb() is True


@pytest.mark.parametrize(
    "soname, package",
    [
        ("libxcb-cursor.so.0", "libxcb-cursor0"),
        ("libxcb-icccm.so.4", "libxcb-icccm4"),
        ("libxkbcommon-x11.so.0", "libxkbcommon-x11-0"),
        ("libxcb-render-util.so.0.0.0", "libxcb-render-util0"),
    ],
)
def test_debian_package_naming(soname, package):
    assert app.debian_package_for(soname) == package


def test_main_exits_cleanly_with_install_hint(x11, monkeypatch, caplog):
    monkeypatch.setattr(app, "_missing_xcb_library", lambda: "libxcb-cursor.so.0")
    monkeypatch.setattr(app, "QApplication", lambda *a: pytest.fail("Qt must not be started"))
    assert app.main() == 1
    assert "libxcb-cursor0" in caplog.text
