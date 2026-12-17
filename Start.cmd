@echo off
cd /d "%~dp0"
uv run --python 3.12 --with-requirements requirements.txt streamlit run app.py --server.address localhost --browser.gatherUsageStats false
if errorlevel 1 pause
