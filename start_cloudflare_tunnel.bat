@echo off
cd /d %~dp0
set CLOUDFLARED=%LOCALAPPDATA%\Microsoft\WinGet\Packages\Cloudflare.cloudflared_Microsoft.Winget.Source_8wekyb3d8bbwe\cloudflared.exe
if exist "%CLOUDFLARED%" (
  "%CLOUDFLARED%" tunnel --protocol http2 --url http://127.0.0.1:8000
) else (
  cloudflared tunnel --protocol http2 --url http://127.0.0.1:8000
)
