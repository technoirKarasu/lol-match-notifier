# Windows で exe を開き、設定画面を screens\ に撮る（サンプル画像用）
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class Win {
  [DllImport("user32.dll")] public static extern IntPtr FindWindow(string c, string t);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
  public struct RECT { public int Left, Top, Right, Bottom; }
}
"@
[Win]::SetProcessDPIAware() | Out-Null
New-Item -ItemType Directory -Force screens | Out-Null
$cfgDir = Join-Path $env:RUNNER_TEMP "demo"
$cfg = Join-Path $cfgDir "config.toml"
New-Item -ItemType Directory -Force $cfgDir | Out-Null

function Shot($name) {
  Start-Sleep -Seconds 6
  $h = [IntPtr]::Zero
  for ($i = 0; $i -lt 60 -and $h -eq [IntPtr]::Zero; $i++) {
    $proc = Get-Process LoLMatchNotifier -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle -eq "LoL Match Notifier" } | Select-Object -First 1
    if ($proc) { $h = $proc.MainWindowHandle } else { Start-Sleep -Milliseconds 500 }
  }
  if ($h -eq [IntPtr]::Zero) {
    Get-Process | Where-Object MainWindowTitle | Format-Table Id, ProcessName, MainWindowTitle | Out-String | Write-Host
    throw "窓が見つかりません"
  }
  [Win]::SetForegroundWindow($h) | Out-Null
  Start-Sleep -Milliseconds 800
  $r = New-Object Win+RECT
  [Win]::GetWindowRect($h, [ref]$r) | Out-Null
  $w = $r.Right - $r.Left; $hgt = $r.Bottom - $r.Top
  $bmp = New-Object System.Drawing.Bitmap $w, $hgt
  $g = [System.Drawing.Graphics]::FromImage($bmp)
  $g.CopyFromScreen($r.Left, $r.Top, 0, 0, $bmp.Size)
  $bmp.Save("screens\$name.png", [System.Drawing.Imaging.ImageFormat]::Png)
  Write-Host "撮影: $name ($w x $hgt)"
}

function Run($name) {
  $exe = (Resolve-Path ".\LoLMatchNotifier.exe").Path
  $p = Start-Process $exe -ArgumentList "--config", "`"$cfg`"" -PassThru
  Shot $name
  Get-Process LoLMatchNotifier -ErrorAction SilentlyContinue | Stop-Process -Force
  Start-Sleep -Seconds 2
  Remove-Item (Join-Path $cfgDir "notifier.lock") -ErrorAction SilentlyContinue
}

# LoL が入っている PC と同じ状態にする（フォルダがあるだけ）
New-Item -ItemType Directory -Force "C:\Riot Games\League of Legends" | Out-Null

# 1. はじめて開いたとき
Run "pc-01-first-launch"

# 2. 合言葉を保存してある状態で開く（自動で監視が始まり、LoL の起動を待つ）
"method = `"ntfy`"`nntfy_topic = `"lol-demo-7kqm-x3fa`"`nphone_accept = true`n" | Set-Content -Encoding utf8 $cfg
Run "pc-02-running"

# 3. LoL のフォルダが見つからない PC（詳細設定が開いた状態で起動する）
Remove-Item -Recurse -Force "C:\Riot Games"
Run "pc-03-advanced"
