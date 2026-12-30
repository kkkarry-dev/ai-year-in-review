@echo off
setlocal
chcp 65001 >nul
where py.exe >nul 2>nul
if not errorlevel 1 goto launcher
where python.exe >nul 2>nul
if not errorlevel 1 goto python
echo Install Python 3.9+ from https://www.python.org/downloads/windows/
pause
exit /b 2
:launcher
py -3 -X utf8 "%~dp0scripts\start.py"
goto finish
:python
python -X utf8 "%~dp0scripts\start.py"
:finish
set "result=%errorlevel%"
pause
exit /b %result%
