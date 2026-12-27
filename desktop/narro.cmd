@echo off
rem The narro command inside the app, for the app itself and for an agent.
setlocal
if not defined NARRO_CONFIG set "NARRO_CONFIG=%APPDATA%\io.github.pakalfz.narro\config.json"
set PYTHONUTF8=1
set PYTHONDONTWRITEBYTECODE=1
set PYTHONNOUSERSITE=1
set PYTHONHOME=
set PYTHONPATH=
"%~dp0..\python\python.exe" -m narro.cli %*
