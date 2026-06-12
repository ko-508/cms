@echo off
cd /d C:\Users\oobak\errorlog

REM Load secrets from cms\.env
for /f "usebackq tokens=1,* delims==" %%A in ("C:\Users\oobak\cms\.env") do (
    if not "%%A"=="" if not "%%A:~0,1%"=="#" set "%%A=%%B"
)

python -m streamlit run cms/app.py

pause
