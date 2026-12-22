@echo off
rem Lance le site du quiz sur ce PC : http://127.0.0.1:5000
rem Ferme cette fenetre pour arreter le site.
cd /d "%~dp0"
rem Recupere la derniere version sur GitHub, puis relance ce fichier (il a pu changer lui aussi).
rem Sans internet ou en cas de souci, le site demarre avec la version deja presente.
if not "%~1"=="maj" (
    echo Recherche de la derniere version du site...
    set "GIT_TERMINAL_PROMPT=0"
    copy /y requirements.txt "%TEMP%\quizz_requirements.txt" >nul
    git -c http.lowSpeedLimit=1000 -c http.lowSpeedTime=15 pull --no-rebase --no-edit || (
        git merge --abort 2>nul
        echo Mise a jour impossible : le site demarre avec la version deja presente.
    )
    fc requirements.txt "%TEMP%\quizz_requirements.txt" >nul || if exist "env\Scripts\python.exe" env\Scripts\python.exe -m pip install -r requirements.txt
    "%~f0" maj
)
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
