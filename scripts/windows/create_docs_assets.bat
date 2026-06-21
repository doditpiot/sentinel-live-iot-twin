@echo off
setlocal
cd /d "%~dp0\..\.."
python tools\create_figures.py
