@echo off
rem Standardgerichte pruefen: startet das Tool und oeffnet den Browser.
rem Dieses Fenster offen lassen, solange gearbeitet wird. Schliessen beendet das Tool.
chcp 65001 >nul
cd /d "%~dp0"
py -3 --version >nul 2>nul
if not errorlevel 1 (
  py -3 server.py %*
  goto ende
)
python --version >nul 2>nul
if not errorlevel 1 (
  python server.py %*
  goto ende
)
echo Python wurde nicht gefunden. Bitte Python 3.9 oder neuer installieren: https://www.python.org/downloads/
echo Oder Claude bitten: "Installiere Standardgerichte pruefen".
pause
exit /b 1
:ende
if errorlevel 1 pause
