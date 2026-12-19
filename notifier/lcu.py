"""League Client (LCU) のローカルAPIを読むための最小クライアント。

LoLクライアントは起動中、インストール先に `lockfile` を置く。中身は
`LeagueClient:<pid>:<port>:<password>:<protocol>` の1行で、
`https://127.0.0.1:<port>` に Basic 認証 (riot / <password>) で接続できる。

このツールが行う操作は、スマホで「承諾」を押したときのマッチ承諾だけ。
自動で承諾することはない。
"""

from __future__ import annotations

import base64
import json
import os
import ssl
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

# よくあるインストール先。config.toml の lockfile_path で上書きできる。
DEFAULT_LOCKFILE_CANDIDATES = [
    r"C:\Riot Games\League of Legends\lockfile",
    r"D:\Riot Games\League of Legends\lockfile",
    r"C:\Program Files\Riot Games\League of Legends\lockfile",
    r"C:\Program Files (x86)\Riot Games\League of Legends\lockfile",
]


class ClientNotRunning(Exception):
    """クライアントが起動していない、または接続できない。"""


@dataclass(frozen=True)
class LockfileInfo:
    process: str
    pid: int
    port: int
    password: str
    protocol: str

    @property
    def base_url(self) -> str:
        return f"{self.protocol}://127.0.0.1:{self.port}"

    @property
    def auth_header(self) -> str:
        token = base64.b64encode(f"riot:{self.password}".encode()).decode()
        return f"Basic {token}"


def parse_lockfile(text: str) -> LockfileInfo:
    parts = text.strip().split(":")
    if len(parts) != 5:
        raise ValueError(f"lockfile の形式が想定と違います（{len(parts)}項目）")
    process, pid, port, password, protocol = parts
    return LockfileInfo(process, int(pid), int(port), password, protocol)


# Riot クライアントが書く、LoL のインストール先の記録（C:\Riot Games 以外に入れた人もここで見つかる）
RIOT_PRODUCT_SETTINGS = (
    r"C:\ProgramData\Riot Games\Metadata\league_of_legends.live\league_of_legends.live.product_settings.yaml"
)


def riot_install_dir(settings_file: str | None = None) -> Path | None:
    """Riot の記録から LoL のフォルダを読む。読めなければ None。"""
    try:
        text = Path(settings_file or RIOT_PRODUCT_SETTINGS).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    for line in text.splitlines():
        key, _, value = line.strip().partition(":")
        if key == "product_install_full_path" and value.strip():
            return Path(value.strip().strip("'\""))
    return None


def lockfile_candidates(configured: str | None = None, settings_file: str | None = None) -> list[str]:
    if configured:
        return [configured]
    found = riot_install_dir(settings_file)
    detected = [str(found / "lockfile")] if found else []
    return detected + DEFAULT_LOCKFILE_CANDIDATES


def find_lockfile(configured: str | None = None, settings_file: str | None = None) -> Path | None:
    """設定されたパス、なければ Riot の記録とよくあるインストール先から lockfile を探す。

    lockfile はクライアントが起動している間だけある。
    """
    for c in lockfile_candidates(configured, settings_file):
        if c and os.path.isfile(c):
            return Path(c)
    return None


def find_install_dir(configured: str | None = None, settings_file: str | None = None) -> Path | None:
    """LoL のフォルダが見つかるか（クライアントが止まっていても分かる）。設定画面の表示用。"""
    for c in lockfile_candidates(configured, settings_file):
        folder = Path(c).parent
        if folder != Path(".") and folder.is_dir():  # Windows 以外では C:\ のパスが「.」になるので除く
            return folder
    return None


def _local_ssl_context() -> ssl.SSLContext:
    # LCU は Riot の自己署名証明書を使う。接続先は 127.0.0.1 固定なので、
    # 証明書検証は行わない（外部への通信には使わないこと）。
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


class LcuClient:
    def __init__(self, info: LockfileInfo, timeout: float = 3.0):
        self.info = info
        self.timeout = timeout
        self._ctx = _local_ssl_context()

    def get(self, path: str):
        return self._request("GET", path)

    def post(self, path: str):
        return self._request("POST", path)

    def _request(self, method: str, path: str):
        req = urllib.request.Request(
            self.info.base_url + path,
            method=method,
            data=b"" if method == "POST" else None,
            headers={"Authorization": self.info.auth_header, "Accept": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout, context=self._ctx) as res:
                body = res.read().decode("utf-8")
        except (urllib.error.URLError, ConnectionError, TimeoutError, OSError) as e:
            raise ClientNotRunning(str(e)) from e
        return json.loads(body) if body else None

    def gameflow_phase(self) -> str:
        """None / Lobby / Matchmaking / ReadyCheck / ChampSelect / InProgress などを返す。"""
        phase = self.get("/lol-gameflow/v1/gameflow-phase")
        return phase if isinstance(phase, str) else "None"

    def ready_check(self) -> dict:
        """承諾待ちの状態。state が InProgress、playerResponse が None なら未回答。"""
        data = self.get("/lol-matchmaking/v1/ready-check")
        return data if isinstance(data, dict) else {}

    def accept_ready_check(self) -> None:
        self.post("/lol-matchmaking/v1/ready-check/accept")
