@echo off
rem Game-Dev-Verify for Godot, from PowerShell or cmd: runs gv.py beside this file (Python 3.8+).
python -c "import sys; sys.exit(sys.version_info < (3, 8))" >nul 2>nul
if %errorlevel%==0 (python -I "%~dp0gv.py" %*) else (py -3 -I "%~dp0gv.py" %*)
exit /b %errorlevel%
