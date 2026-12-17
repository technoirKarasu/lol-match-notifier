"""LoL Match Notifier を設定画面つきで起動する（ダブルクリック用）。

exe 版もこのファイルから作っている（GitHub Actions の PyInstaller）。
"""

import sys

from notifier.gui import main

if __name__ == "__main__":
    sys.exit(main())
