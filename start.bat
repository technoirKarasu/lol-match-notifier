@echo off
rem 黒い窓なしで LoL Match Notifier を動かす（ログは notifier.log、止めるときは stop.bat）
cd /d %~dp0
start "" pyw -m notifier --background
