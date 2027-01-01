@echo off
rem Lance le site du quiz sur ce PC : http://127.0.0.1:5000
rem Ferme cette fenetre pour arreter le site.
cd /d "%~dp0"
if not exist "env\Scripts\python.exe" (
    echo Environnement Python introuvable : cree-le avec "python -m venv env",
    echo puis installe les dependances avec "env\Scripts\pip install -r requirements.txt".
    pause
    exit /b 1
)
rem Cle de session generee a chaque lancement, et base SQLite locale :
rem rien n'est ecrit dans la base Supabase.
for /f %%k in ('env\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"') do set "SECRET_KEY=%%k"
set "DATABASE_URL=sqlite:///local.db"
rem Ouvre le navigateur une fois le serveur demarre
start "" /min cmd /c "timeout /t 3 /nobreak >nul & start http://127.0.0.1:5000"
env\Scripts\python.exe app.py
pause
