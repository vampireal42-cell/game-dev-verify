@echo off
python -c "import sys; sys.exit(sys.version_info < (3, 8))" >nul 2>nul
if %errorlevel%==0 (python -I "%~dp0gv-unity.py" %*) else (py -3 -I "%~dp0gv-unity.py" %*)
exit /b %errorlevel%
