@echo off
setlocal DisableDelayedExpansion
chcp 65001 >nul
if not exist "%~dp0ocr_start.py" (
    echo [BLAD] Brak ocr_start.py. Rozpakuj caly pakiet v20.
    exit /b 1
)
for %%V in (3.12 3.11) do (
    py -%%V -c "import sys" >nul 2>&1
    if not errorlevel 1 (
        set "PYVER=-%%V"
        goto :START
    )
)
python -X utf8 "%~dp0ocr_start.py" update "%~1"
goto :END
:START
py %PYVER% -X utf8 "%~dp0ocr_start.py" update "%~1"
:END
set "RESULT=%ERRORLEVEL%"
if not defined OCR_NO_PAUSE pause
exit /b %RESULT%
