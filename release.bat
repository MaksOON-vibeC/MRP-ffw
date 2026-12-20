@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion

rem ============================================================
rem  release.bat — автоматический выпуск релиза MatreshkaHelper
rem  Использование: release.bat "Краткое описание изменений"
rem  Если аргумент не передан, используется "Патч и улучшения".
rem ============================================================

if "%~1"=="" (set "DESC=Патч и улучшения") else (set "DESC=%~1")

echo.
echo === Шаг 1/6: Чтение текущей версии ===
for /f "delims=" %%i in ('.venv\Scripts\python.exe -c "from app.version import APP_VERSION; print(APP_VERSION)"') do set VER=%%i
if not defined VER (
    echo Ошибка: не удалось прочитать APP_VERSION из app\version.py!
    exit /b 1
)
echo Текущая версия: v%VER%
echo Описание релиза: %DESC%

echo.
echo === Шаг 2/6: Сборка MatreshkaHelper.exe (PyInstaller) ===
.venv\Scripts\pyinstaller.exe --noconfirm --onefile --windowed --name "MatreshkaHelper" --add-data "app/static;app/static" --hidden-import="uvicorn.logging" --hidden-import="uvicorn.loops" --hidden-import="uvicorn.loops.auto" --hidden-import="uvicorn.protocols" --hidden-import="uvicorn.protocols.http" --hidden-import="uvicorn.protocols.http.auto" --hidden-import="uvicorn.protocols.websockets" --hidden-import="uvicorn.protocols.websockets.auto" --hidden-import="uvicorn.lifespan" --hidden-import="uvicorn.lifespan.on" run_desktop.py
if errorlevel 1 (
    echo Ошибка сборки PyInstaller!
    exit /b 1
)

echo.
echo === Сборка установщика Inno Setup ===
set "ISCC=C:\Program Files\Inno Setup 7\ISCC.exe"
if exist "%ISCC%" (
    "%ISCC%" installer.iss
    if errorlevel 1 (
        echo Ошибка компиляции установщика!
        exit /b 1
    )
) else (
    echo ВНИМАНИЕ: Inno Setup 7 не найден — установщик не будет собран.
)

echo.
echo === Шаг 3/6: Проверка артефактов сборки ===
if not exist "dist\MatreshkaHelper.exe" (
    echo Ошибка: dist\MatreshkaHelper.exe не найден!
    exit /b 1
)
if not exist "dist\MatreshkaHelper_Setup.exe" (
    echo Ошибка: dist\MatreshkaHelper_Setup.exe не найден!
    exit /b 1
)
echo Артефакты на месте: dist\MatreshkaHelper.exe, dist\MatreshkaHelper_Setup.exe

echo.
echo === Шаг 4/6: Git commit и push ===
git add .
if errorlevel 1 (
    echo Ошибка git add!
    exit /b 1
)
git commit -m "Release v%VER%: %DESC%"
if errorlevel 1 (
    echo Ошибка git commit!
    exit /b 1
)
git push origin main
if errorlevel 1 (
    echo Ошибка git push!
    exit /b 1
)

echo.
echo === Шаг 5/6: Публикация GitHub Release через gh CLI ===
gh release create "v%VER%" "dist\MatreshkaHelper.exe" "dist\MatreshkaHelper_Setup.exe" --title "v%VER%" --notes "%DESC%"
if errorlevel 1 (
    echo Ошибка публикации GitHub Release! Проверьте авторизацию gh auth status.
    exit /b 1
)

echo.
echo === Шаг 6/6: Готово ===
echo Релиз v%VER% успешно опубликован на GitHub!

endlocal