@echo off
cd /d "%~dp0"
py -m venv .venv
if errorlevel 1 python -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install -r requirements.txt
if errorlevel 1 goto :failed
python manage.py migrate
if errorlevel 1 goto :failed
python manage.py seed_demo
if errorlevel 1 goto :failed
echo Open http://127.0.0.1:8000
python manage.py runserver
goto :eof
:failed
echo Setup failed. Read the error above and README.md.
pause
