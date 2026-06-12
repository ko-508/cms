@echo off
cd /d C:\Users\oobak\errorlog

set GH_REPO=ko-508/errorlog

REM Set the following variables in your environment or .env before running:
REM   GH_TOKEN=<your GitHub PAT>
REM   ANTHROPIC_API_KEY=<your Anthropic API key>

python -m streamlit run cms/app.py

pause
