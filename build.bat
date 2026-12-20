@echo off
chcp 65001 >nul
echo Сборка MatreshkaHelper.exe...
.venv\Scripts\pyinstaller.exe --noconfirm --onefile --windowed --name "MatreshkaHelper" --add-data "app/static;app/static" --hidden-import="uvicorn.logging" --hidden-import="uvicorn.loops" --hidden-import="uvicorn.loops.auto" --hidden-import="uvicorn.protocols" --hidden-import="uvicorn.protocols.http" --hidden-import="uvicorn.protocols.http.auto" --hidden-import="uvicorn.protocols.websockets" --hidden-import="uvicorn.protocols.websockets.auto" --hidden-import="uvicorn.lifespan" --hidden-import="uvicorn.lifespan.on" run_desktop.py
if errorlevel 1 (
    echo Ошибка сборки PyInstaller!
    pause
    exit /b 1
)
echo Готово! Исполняемый файл находится в папке dist\MatreshkaHelper.exe

rem ---- Сборка установщика Inno Setup (если он установлен) ----
set "ISCC=C:\Program Files\Inno Setup 7\ISCC.exe"
if exist "%ISCC%" (
    echo Компиляция установщика installer.iss...
    "%ISCC%" installer.iss
    if errorlevel 1 (
        echo Ошибка компиляции установщика!
        pause
        exit /b 1
    )
    echo Установщик готов: dist\MatreshkaHelper_Setup.exe
) else (
    echo Inno Setup 7 не найден — пропускаю шаг установщика.
    echo Скачайте с https://jrsoftware.org/isdl.php и повторите сборку для получения MatreshkaHelper_Setup.exe
)
pause