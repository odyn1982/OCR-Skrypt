@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion
cd /d "%~dp0"

echo ============================================================
echo   OCR KOMPUTER 2: NVIDIA RTX 3060 Ti 8 GB - CUDA 12.6 - v17
echo   PaddleOCR-VL MAX JAKOSC + TURBO GPU + polski slownik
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
set "VENV_DIR=%~dp0.venv_ocr_gpu"
if not exist "!VENV_DIR!\Scripts\python.exe" if exist "%~dp0.venv_rtx3060ti\Scripts\python.exe" set "VENV_DIR=%~dp0.venv_rtx3060ti"
set "VENV_PY=!VENV_DIR!\Scripts\python.exe"
if exist "!VENV_DIR!\.installed_ok" goto :SELECT_PDF

if not exist "!VENV_PY!" echo [1/3] Tworzenie srodowiska GPU !VENV_DIR! ...
if not exist "!VENV_PY!" !PY_CMD! -m venv "!VENV_DIR!"
if errorlevel 1 goto :VENV_ERROR

echo [2/3] Aktualizacja pip ...
"!VENV_PY!" -m pip install --upgrade pip

echo [3/3] Instalacja PaddlePaddle GPU CUDA 12.6 + PaddleOCR-VL + slownik ...
"!VENV_PY!" -m pip install paddlepaddle-gpu -i https://www.paddlepaddle.org.cn/packages/stable/cu126/
if errorlevel 1 goto :PIP_ERROR
"!VENV_PY!" -m pip install -U -r "%~dp0requirements_gpu.txt"
if errorlevel 1 goto :PIP_ERROR

echo ok> "!VENV_DIR!\.installed_ok"
echo Instalacja GPU zakonczona pomyslnie!
echo.

:SELECT_PDF
set "PDF_FILE=%~1"
if defined PDF_FILE goto :MENU

for %%F in (*HDv4*.pdf *HD_v4*.pdf) do if not defined PDF_FILE set "PDF_FILE=%%~fF"
if defined PDF_FILE goto :MENU

for %%F in (*.pdf) do if not defined PDF_FILE set "PDF_FILE=%%~fF"
if defined PDF_FILE goto :MENU

echo [BRAK PLIKU PDF] Wrzuc plik PDF do tego folderu albo przeciagnij go na START_OCR_RTX3060Ti.bat.
pause
exit /b 1

:MENU
"!VENV_PY!" -c "import spylls" >nul 2>&1
if errorlevel 1 echo [INFO] Doinstalowywanie lekkiego modulu slownika PL spylls ...
if errorlevel 1 "!VENV_PY!" -m pip install spylls

echo Plik PDF: !PDF_FILE!
echo.
echo   [1] Szybki test 1 strony - MAX JAKOSC PaddleOCR-VL na GPU - domyslnie str. 154
echo   [2] Pelny OCR calej ksiazki - MAX JAKOSC PaddleOCR-VL na GPU
echo   [3] Pelny OCR calej ksiazki - TURBO GPU PP-OCR - kilka minut
echo.
set "RTX_OPT=1"
choice /c 123 /m "Wybierz 1, 2 lub 3"
if errorlevel 3 set "RTX_OPT=3"
if errorlevel 2 if not "!RTX_OPT!"=="3" set "RTX_OPT=2"

echo.
echo Gdzie umiescic przypisy?
echo   [1] Na dole strony - jak w ksiazce
echo   [2] Na koncu pliku jako klikalne lacza z powrotem
echo.
set "FN_MODE=bottom"
choice /c 12 /m "Wybierz 1 lub 2"
if errorlevel 2 set "FN_MODE=end"

if "!RTX_OPT!"=="3" goto :TURBO
if "!RTX_OPT!"=="2" goto :FULL_VL

set "TEST_PAGE=154"
set /p "TEST_PAGE=Podaj numer strony do testu [Enter = 154]: "
echo.
"!VENV_PY!" "%~dp0ocr_silnik.py" --run "!PDF_FILE!" --mode vl --footnotes !FN_MODE! --start !TEST_PAGE! --end !TEST_PAGE! -o "%~dp0test_rtx_str_!TEST_PAGE!.md"
goto :DONE

:FULL_VL
echo.
"!VENV_PY!" "%~dp0ocr_silnik.py" --run "!PDF_FILE!" --mode vl --footnotes !FN_MODE!
goto :DONE

:TURBO
echo.
"!VENV_PY!" "%~dp0ocr_silnik.py" --run "!PDF_FILE!" --mode turbo --footnotes !FN_MODE!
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
echo [BLAD] Instalacja pakietow GPU nie powiodla sie.
pause
exit /b 1

:DONE
echo.
pause
exit /b 0
