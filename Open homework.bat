@echo off
"%LOCALAPPDATA%\Python\bin\python.exe" "%~dp0homework.py" %*
if errorlevel 1 pause
