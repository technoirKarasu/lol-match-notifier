#!/usr/bin/env bash
# エミュレーターでアプリを開き、主な画面を screens/ に撮る（サンプル画像用）
set -euo pipefail
PKG=io.github.technoirkarasu.lolnotifier
OUT=screens
mkdir -p "$OUT"

shot() { sleep "${2:-2}"; adb exec-out screencap -p > "$OUT/$1.png"; echo "撮影: $1"; }

# 画面の中から、文字が一致する部品の真ん中を押す
tap_text() {
  rm -f ui.xml
  for _ in 1 2 3 4 5; do
    adb shell rm -f /sdcard/ui.xml
    if adb shell uiautomator dump /sdcard/ui.xml 2>&1 | grep -q "dumped to"; then
      adb pull /sdcard/ui.xml ui.xml >/dev/null && break
    fi
    sleep 1
  done
  read -r x y < <(python3 - "$1" <<'PY'
import re, sys
import xml.etree.ElementTree as ET
want = sys.argv[1]
for node in ET.parse("ui.xml").iter("node"):
    if node.get("text", "").startswith(want) or (want == "EDIT" and node.get("class") == "android.widget.EditText"):
        x1, y1, x2, y2 = map(int, re.findall(r"\d+", node.get("bounds")))
        print((x1 + x2) // 2, (y1 + y2) // 2)
        break
else:
    sys.exit(f"見つかりません: {want}")
PY
)
  adb shell input tap "$x" "$y"
}

adb install -r lol-match-notifier.apk
adb shell pm grant "$PKG" android.permission.POST_NOTIFICATIONS || true

# 1. はじめて開いたとき（起動画面が消えて、設定画面が出るまで待つ）
adb shell am start -n "$PKG/.MainActivity"
for _ in $(seq 1 30); do
  adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1 || true
  if adb shell cat /sdcard/ui.xml 2>/dev/null | grep -q "待ち受けを開始"; then break; fi
  sleep 1
done
shot 01-first-launch 2

# 2. 合言葉を入れて開始（ほかのアプリの上に表示などは、まだ許可していない）
tap_text EDIT
adb shell input text "lol-demo-$(head -c 4 /dev/urandom | od -An -tx1 | tr -d ' \n')"
adb shell input keyevent KEYCODE_BACK
sleep 1
tap_text "待ち受けを開始"
shot 02-missing-permissions 8

# 3. 許可がそろった状態
adb shell appops set "$PKG" SYSTEM_ALERT_WINDOW allow
adb shell appops set "$PKG" USE_FULL_SCREEN_INTENT allow || true
adb shell dumpsys deviceidle whitelist +"$PKG" >/dev/null
shot 03-ready 4

# 4. 下まで見たところ（③ 試す・使っている最中の出し方）
adb shell input swipe 540 1800 540 900 600
shot 04-scrolled 2

