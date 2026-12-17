@echo off
cd /d "%~dp0"
uv run --python 3.12 --with langgraph==1.2.22 --with pydantic==2.14.3 python shop.py
if errorlevel 1 pause
