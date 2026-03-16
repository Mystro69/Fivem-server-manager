@echo off
title FiveM Server Manager
cd /d "%~dp0"
echo Installing dependencies...
python -m pip install -r requirements.txt --quiet
python main.py
