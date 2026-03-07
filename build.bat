@echo off
:: build.bat — Build MediaCenter.exe en un clic
:: Place ce fichier dans le dossier media-player/ et double-clique dessus.

echo.
echo ============================================
echo   Build MediaCenter.exe
echo ============================================
echo.

:: Vérifier Python
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERREUR] Python n'est pas installe ou pas dans le PATH.
    pause
    exit /b 1
)

:: Installer/mettre à jour les dépendances
echo [1/3] Installation des dependances...
pip install -r requirements.txt --quiet
pip install pyinstaller --quiet

:: Fermer l'application si elle tourne (sinon l'exe est verrouillé)
taskkill /f /im MediaCenter.exe >nul 2>&1

:: Nettoyer les anciens builds
echo [2/3] Nettoyage de l'ancien build...
if exist "dist\MediaCenter.exe" del /f /q "dist\MediaCenter.exe" 2>nul
if exist "build" rmdir /s /q "build" 2>nul

:: Build
echo [3/3] Build en cours (peut prendre 1-2 minutes)...
pyinstaller media_center.spec --noconfirm

if errorlevel 1 (
    echo.
    echo [ERREUR] Le build a echoue. Voir les messages ci-dessus.
    pause
    exit /b 1
)

echo.
echo ============================================
echo   Build termine !
echo   EXE : dist\MediaCenter.exe
echo ============================================
echo.
echo Vous pouvez copier MediaCenter.exe n'importe ou.
echo VLC doit rester installe sur la machine.
echo.

:: Ouvrir le dossier dist
explorer dist

pause
