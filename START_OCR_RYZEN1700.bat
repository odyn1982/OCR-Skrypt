@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion
cd /d "%~dp0"

echo ============================================================
echo   OCR KOMPUTER 1: AMD Ryzen 7 1700 + GTX 1050 Ti - v10
echo   Tryb CPU 8 watkow + polski slownik + przypisy
echo ============================================================
echo.

if not exist "%~dp0ocr_silnik.py" goto :MISSING_PY

set "PY_CMD="
py -3.12 -c "import sys; raise SystemExit(0)" >nul 2>&1
if not errorlevel 1 set "PY_CMD=py -3.12"
if defined PY_CMD goto :FOUND_PYTHON

py -3.11 -c "import sys; raise SystemExit(0)" >nul 2>&1
if not errorlevel 1 set "PY_CMD=py -3.11"
if defined PY_CMD goto :FOUND_PYTHON

py -3.10 -c "import sys; raise SystemExit(0)" >nul 2>&1
if not errorlevel 1 set "PY_CMD=py -3.10"
if defined PY_CMD goto :FOUND_PYTHON

py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3,9) else 1)" >nul 2>&1
if not errorlevel 1 set "PY_CMD=py -3"
if defined PY_CMD goto :FOUND_PYTHON

python -c "import sys; raise SystemExit(0 if sys.version_info >= (3,9) else 1)" >nul 2>&1
if not errorlevel 1 set "PY_CMD=python"
if defined PY_CMD goto :FOUND_PYTHON

echo [BRAK PYTHONA] Zainstaluj Python 3.12 lub uruchom START_OCR_AUTO.bat.
pause
exit /b 1

:FOUND_PYTHON
set "VENV_DIR=%~dp0.venv_ryzen"
if not exist "!VENV_DIR!\Scripts\python.exe" if exist "%~dp0.venv_ocr_cpu\Scripts\python.exe" set "VENV_DIR=%~dp0.venv_ocr_cpu"
set "VENV_PY=!VENV_DIR!\Scripts\python.exe"
if exist "!VENV_DIR!\.installed_ok" goto :SELECT_PDF

if not exist "!VENV_PY!" echo [1/3] Tworzenie srodowiska CPU !VENV_DIR! ...
if not exist "!VENV_PY!" !PY_CMD! -m venv "!VENV_DIR!"
if errorlevel 1 goto :VENV_ERROR

echo [2/3] Aktualizacja pip ...
"!VENV_PY!" -m pip install --upgrade pip

echo [3/3] Instalacja PaddlePaddle CPU + PaddleOCR + slownik ...
"!VENV_PY!" -m pip install paddlepaddle
if errorlevel 1 goto :PIP_ERROR
"!VENV_PY!" -m pip install -U -r "%~dp0requirements_cpu.txt"
if errorlevel 1 goto :PIP_ERROR

echo ok> "!VENV_DIR!\.installed_ok"
echo Instalacja zakonczona pomyslnie!
echo.

:SELECT_PDF
set "PDF_FILE=%~1"
if defined PDF_FILE goto :MENU

for %%F in (*HDv4*.pdf *HD_v4*.pdf) do if not defined PDF_FILE set "PDF_FILE=%%~fF"
if defined PDF_FILE goto :MENU

for %%F in (*.pdf) do if not defined PDF_FILE set "PDF_FILE=%%~fF"
if defined PDF_FILE goto :MENU

echo [BRAK PLIKU PDF] Wrzuc plik PDF do tego folderu albo przeciagnij go na START_OCR_RYZEN1700.bat.
pause
exit /b 1

:MENU
"!VENV_PY!" -c "import spylls" >nul 2>&1
if errorlevel 1 echo [INFO] Doinstalowywanie lekkiego modulu slownika PL spylls ...
if errorlevel 1 "!VENV_PY!" -m pip install spylls

echo Plik PDF: !PDF_FILE!
echo.
echo   [1] Szybki test 1 strony - domyslnie str. 154
echo   [2] Pelny OCR calej ksiazki na 8 watkach Ryzena 1700
echo.
set "IS_FULL=0"
choice /c 12 /m "Wybierz 1 lub 2"
if errorlevel 2 set "IS_FULL=1"

echo.
echo Gdzie umiescic przypisy?
echo   [1] Na dole strony - jak w ksiazce
echo   [2] Na koncu pliku jako klikalne lacza z powrotem
echo.
set "FN_MODE=bottom"
choice /c 12 /m "Wybierz 1 lub 2"
if errorlevel 2 set "FN_MODE=end"

if "!IS_FULL!"=="1" goto :FULL

set "TEST_PAGE=154"
set /p "TEST_PAGE=Podaj numer strony do testu [Enter = 154]: "
echo.
"!VENV_PY!" "%~dp0ocr_silnik.py" --run "!PDF_FILE!" --mode cpu --threads 8 --footnotes !FN_MODE! --start !TEST_PAGE! --end !TEST_PAGE! -o "%~dp0test_ryzen_str_!TEST_PAGE!.md"
goto :DONE

:FULL
echo.
"!VENV_PY!" "%~dp0ocr_silnik.py" --run "!PDF_FILE!" --mode cpu --threads 8 --footnotes !FN_MODE!
goto :DONE

:MISSING_PY
echo [BLAD] Brak pliku ocr_silnik.py. Rozpakuj cale archiwum ZIP!
pause
exit /b 1

:VENV_ERROR
echo [BLAD] Nie udalo sie utworzyc srodowiska venv.
pause
exit /b 1

:PIP_ERROR
echo [BLAD] Instalacja pakietow nie powiodla sie.
pause
exit /b 1

:DONE
echo.
pause
exit /b 0
