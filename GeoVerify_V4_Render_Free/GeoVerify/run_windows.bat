\
@echo off
cd /d "%~dp0"
if not exist .venv py -3 -m venv .venv
call .venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
set GEOVERIFY_SECRET=LOCAL_ONLY_CHANGE_ME
set GEOVERIFY_ADMIN_USER=admin
set GEOVERIFY_ADMIN_PASSWORD=ChangeThisPassword!2026
set GEOVERIFY_PUBLIC_URL=http://127.0.0.1:5000
flask --app app init-db
python app.py
pause
