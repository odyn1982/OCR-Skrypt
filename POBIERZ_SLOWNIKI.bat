@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion
cd /d "%~dp0"

echo ============================================================
echo   POBIERANIE PELNYCH POLSKICH SLOWNIKOW ODMIAN (slownik_pl)
echo ============================================================
echo.

if not exist "%~dp0ocr_silnik.py" goto :MISSING_PY

set "PY_RUN="
if exist "%~dp0.venv_ryzen\Scripts\python.exe" set "PY_RUN=%~dp0.venv_ryzen\Scripts\python.exe"
if not defined PY_RUN if exist "%~dp0.venv_ocr_cpu\Scripts\python.exe" set "PY_RUN=%~dp0.venv_ocr_cpu\Scripts\python.exe"
if not defined PY_RUN if exist "%~dp0.venv_ocr_gpu\Scripts\python.exe" set "PY_RUN=%~dp0.venv_ocr_gpu\Scripts\python.exe"
if not defined PY_RUN if exist "%~dp0.venv_rtx3060ti\Scripts\python.exe" set "PY_RUN=%~dp0.venv_rtx3060ti\Scripts\python.exe"
if not defined PY_RUN if exist "%~dp0.venv_ocr\Scripts\python.exe" set "PY_RUN=%~dp0.venv_ocr\Scripts\python.exe"
if defined PY_RUN goto :DO_DL

py -3 -c "import sys; raise SystemExit(0)" >nul 2>&1
if not errorlevel 1 set "PY_RUN=py -3"
if defined PY_RUN goto :DO_DL

python -c "import sys; raise SystemExit(0)" >nul 2>&1
if not errorlevel 1 set "PY_RUN=python"
if defined PY_RUN goto :DO_DL

echo [BRAK PYTHONA] Uruchom najpierw START_OCR_AUTO.bat.
goto :DONE

:DO_DL
if /i "!PY_RUN!"=="py -3" goto :DO_DL_PY3
"!PY_RUN!" "%~dp0ocr_silnik.py" --download-dicts
goto :DONE

:DO_DL_PY3
py -3 "%~dp0ocr_silnik.py" --download-dicts
goto :DONE

:MISSING_PY
echo [BLAD] Brak pliku ocr_silnik.py w tym folderze.

:DONE
echo.
pause
exit /b 0
