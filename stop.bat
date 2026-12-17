@echo off
rem start.bat ‚Å“®‚©‚µ‚½ LoL Match Notifier ‚ðŽ~‚ß‚é
cd /d %~dp0
if not exist notifier.pid (
  echo “®‚¢‚Ä‚¢‚Ü‚¹‚ñB
  timeout /t 3 >nul
  exit /b
)
set /p PID=<notifier.pid
rem ”Ô†‚ª•Ê‚ÌƒvƒƒOƒ‰ƒ€‚ÉŽg‚¢‰ñ‚³‚ê‚Ä‚¢‚Ä‚àŽ~‚ß‚È‚¢‚æ‚¤Apythonw.exe ‚Ì‚Æ‚«‚¾‚¯Ž~‚ß‚é
taskkill /F /FI "PID eq %PID%" /FI "IMAGENAME eq pythonw.exe" >nul 2>&1
del notifier.pid
echo Ž~‚ß‚Ü‚µ‚½B
timeout /t 3 >nul
