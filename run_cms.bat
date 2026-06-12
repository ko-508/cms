@echo off
cd /d C:\Users\oobak\errorlog

for /f "usebackq tokens=1,* delims==" %%A in ("C:\Users\oobak\cms\.env") do set "%%A=%%B"

python -m streamlit run cms/app.py

pause
