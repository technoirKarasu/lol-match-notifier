"""Windows の起動時に自動で立ち上げる設定（ログインしているユーザーだけ。管理者権限は不要）。

HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run に1行足すだけで、
外したいときは値を消す。Windows の「設定 > アプリ > スタートアップ」からもオフにできる。
"""

from __future__ import annotations

import sys
from pathlib import Path

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "LoLMatchNotifier"


def supported() -> bool:
    return sys.platform == "win32"


def command_line() -> str:
    """起動時に実行するコマンド。最小化した状態で監視を始める。"""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --minimized'
    exe = Path(sys.executable)
    pythonw = exe.with_name("pythonw.exe")
    if pythonw.exists():
        exe = pythonw
    script = Path(__file__).resolve().parent.parent / "app.pyw"
    return f'"{exe}" "{script}" --minimized'


def is_enabled() -> bool:
    if not supported():
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            winreg.QueryValueEx(key, VALUE_NAME)
            return True
    except OSError:
        return False


def set_enabled(enabled: bool) -> None:
    if not supported():
        raise OSError("自動起動は Windows でだけ設定できます")
    import winreg

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
        if enabled:
            winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, command_line())
        else:
            try:
                winreg.DeleteValue(key, VALUE_NAME)
            except FileNotFoundError:
                pass
