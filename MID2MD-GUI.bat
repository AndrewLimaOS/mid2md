@echo off
rem MID2MD GUI (Qt/PySide6) - Windows
where pyw >nul 2>nul
if %errorlevel%==0 (start "" pyw "%~dp0mid2md_gui.py" %*) else (start "" pythonw "%~dp0mid2md_gui.py" %*)
