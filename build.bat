@echo off
REM Builds FileMonitor.exe on Windows.
python -m venv .venv || exit /b 1
call .venv\Scripts\activate.bat
pip install -r requirements.txt pyinstaller || exit /b 1
pyinstaller --onefile --name FileMonitor --console ^
  --add-data "templates;templates" --add-data "static;static" ^
  --collect-submodules watchdog --collect-submodules sqlalchemy.dialects.sqlite ^
  main.py || exit /b 1
echo Done: dist\FileMonitor.exe
