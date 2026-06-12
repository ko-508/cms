@echo off
cd /d C:\Users\oobak\cms

for /f "usebackq tokens=1,* delims==" %%A in ("C:\Users\oobak\cms\.env") do set "%%A=%%B"

python -m streamlit run app.py

pause
