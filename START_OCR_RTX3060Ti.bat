@echo off
setlocal DisableDelayedExpansion
chcp 65001 >nul
title OCR-Skrypt  -  RTX 3060 Ti
set "OCR_START_MENU=1"
for %%F in (ocr_start.py ocr_menu.py ocr_silnik.py VERSION) do (
    if not exist "%~dp0%%F" (
        echo.
        echo   OCR-Skrypt   /   RTX 3060 Ti
        echo   Brak pliku %%F. Rozpakuj cały pakiet w folderze programu.
        set "RESULT=1"
        goto :END
    )
)
for %%V in (3.12 3.11) do (
    py -%%V -c "import sys" >nul 2>&1
    if not errorlevel 1 (
        set "PYVER=-%%V"
        goto :START
    )
)
python -c "import sys; sys.exit(0 if (3,11) <= sys.version_info[:2] <= (3,12) else 1)" >nul 2>&1
if errorlevel 1 (
    echo.
    echo   OCR-Skrypt   /   RTX 3060 Ti
    echo   Zainstaluj Python 3.12 x64 z programem py i spróbuj ponownie.
    set "RESULT=1"
    goto :END
)
python -X utf8 "%~dp0ocr_start.py" gpu "%~1"
goto :RESULT
:START
py %PYVER% -X utf8 "%~dp0ocr_start.py" gpu "%~1"
:RESULT
set "RESULT=%ERRORLEVEL%"
:END
if not "%RESULT%"=="0" if not defined OCR_NO_PAUSE (
    echo.
    echo   Naciśnij dowolny klawisz, aby zamknąć okno.
    pause >nul
)
exit /b %RESULT%
