@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion
cd /d "%~dp0"

echo ============================================================
echo   KOREKTA SLOWNIKOWA + PRZYPISY NA ISTNIEJACYM PLIKU .MD
echo ============================================================
echo.

if not exist "%~dp0ocr_silnik.py" goto :MISSING_PY

set "PY_RUN="
if exist "%~dp0.venv_ryzen\Scripts\python.exe" set "PY_RUN=%~dp0.venv_ryzen\Scripts\python.exe"
if not defined PY_RUN if exist "%~dp0.venv_ocr_cpu\Scripts\python.exe" set "PY_RUN=%~dp0.venv_ocr_cpu\Scripts\python.exe"
if not defined PY_RUN if exist "%~dp0.venv_ocr_gpu\Scripts\python.exe" set "PY_RUN=%~dp0.venv_ocr_gpu\Scripts\python.exe"
if not defined PY_RUN if exist "%~dp0.venv_rtx3060ti\Scripts\python.exe" set "PY_RUN=%~dp0.venv_rtx3060ti\Scripts\python.exe"
if not defined PY_RUN if exist "%~dp0.venv_ocr\Scripts\python.exe" set "PY_RUN=%~dp0.venv_ocr\Scripts\python.exe"

if defined PY_RUN goto :CHECK_DEPS

py -3 -c "import sys; raise SystemExit(0)" >nul 2>&1
if not errorlevel 1 set "PY_RUN=py -3"
if defined PY_RUN goto :CHECK_DEPS

python -c "import sys; raise SystemExit(0)" >nul 2>&1
if not errorlevel 1 set "PY_RUN=python"
if defined PY_RUN goto :CHECK_DEPS

echo [BRAK PYTHONA] Uruchom najpierw START_OCR_AUTO.bat.
pause
exit /b 1

:CHECK_DEPS
if /i "!PY_RUN!"=="py -3" goto :CHECK_DEPS_PY3
"!PY_RUN!" -c "import spylls, markdown" >nul 2>&1
if not errorlevel 1 goto :SELECT_MD
echo [INFO] Doinstalowywanie modulow spylls i markdown ...
"!PY_RUN!" -m pip install spylls markdown
if errorlevel 1 goto :PIP_ERR
goto :SELECT_MD

:CHECK_DEPS_PY3
py -3 -c "import spylls, markdown" >nul 2>&1
if not errorlevel 1 goto :SELECT_MD
echo [INFO] Doinstalowywanie modulow spylls i markdown ...
py -3 -m pip install spylls markdown
if errorlevel 1 goto :PIP_ERR

:SELECT_MD
set "MD_FILE=%~1"
if defined MD_FILE goto :ASK_FN

echo Dostepne pliki .md w tym folderze:
for %%F in (*.md) do echo   - %%F
for %%F in (*.md) do if not defined MD_FILE set "MD_FILE=%%~fF"
if not defined MD_FILE goto :NO_MD

echo.
set "USER_MD="
set /p "USER_MD=Wpisz nazwe pliku .md do poprawy [Enter = pierwsza z listy]: "
if defined USER_MD set "MD_FILE=%~dp0!USER_MD!"

:ASK_FN
if not exist "!MD_FILE!" goto :NO_MD
echo.
echo Gdzie umiescic przypisy?
echo   [1] Na dole strony - jak w ksiazce
echo   [2] Na koncu pliku jako klikalne lacza z powrotem
echo.
set "FN_MODE=bottom"
choice /c 12 /m "Wybierz 1 lub 2"
if errorlevel 2 set "FN_MODE=end"

echo.
echo Poprawianie pliku: !MD_FILE!
echo.
if /i "!PY_RUN!"=="py -3" goto :RUN_PY3
"!PY_RUN!" "%~dp0ocr_silnik.py" --fix-file "!MD_FILE!" --footnotes !FN_MODE!
goto :DONE

:RUN_PY3
py -3 "%~dp0ocr_silnik.py" --fix-file "!MD_FILE!" --footnotes !FN_MODE!
goto :DONE

:MISSING_PY
echo [BLAD] Brak pliku ocr_silnik.py w tym folderze.
goto :DONE

:NO_MD
echo [BRAK PLIKU .MD] Przeciagnij plik .md na POPRAW_SLOWNIKIEM.bat albo wrzuc go do tego folderu.
goto :DONE

:PIP_ERR
echo [BLAD] Nie udalo sie zainstalowac pakietow spylls/markdown.
goto :DONE

:DONE
echo.
pause
exit /b 0
