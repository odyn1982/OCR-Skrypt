@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion
cd /d "%~dp0"

echo ============================================================
echo   UNIWERSALNY OCR KSIAZKI PDF NA WINDOWS - AUTO-DETEKCJA v16
echo ============================================================
echo.

if not exist "%~dp0ocr_silnik.py" goto :MISSING_PY

REM --- 1. Wykrycie Pythona 3.9 - 3.12 ---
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

echo [BRAK PYTHONA] Nie wykryto Pythona 3.9+ w systemie.
choice /c TN /m "Czy zainstalowac Python 3.12 automatycznie przez winget"
if errorlevel 2 goto :NO_PYTHON_EXIT

winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
echo Python zostal zainstalowany. Zamknij to okno i kliknij START_OCR_AUTO.bat ponownie.
pause
exit /b 0

:NO_PYTHON_EXIT
echo Zainstaluj Python 3.12 z https://www.python.org/downloads/ i zaznacz Add Python to PATH.
pause
exit /b 1

:FOUND_PYTHON
REM --- 2. Wykrycie sprzetu i rekomendacja ---
set "PROBE_BAT=%~dp0_ocr_hw_tmp.bat"
if exist "!PROBE_BAT!" del /q "!PROBE_BAT!" >nul 2>&1

!PY_CMD! "%~dp0ocr_silnik.py" --probe-bat "!PROBE_BAT!"
if errorlevel 1 goto :PROBE_ERROR
if not exist "!PROBE_BAT!" goto :PROBE_ERROR

call "!PROBE_BAT!"
del /q "!PROBE_BAT!" >nul 2>&1

REM --- 3. Wybor pliku PDF ---
set "PDF_FILE=%~1"
if defined PDF_FILE goto :FOUND_PDF

for %%F in (*HDv4*.pdf *HD_v4*.pdf) do if not defined PDF_FILE set "PDF_FILE=%%~fF"
if defined PDF_FILE goto :FOUND_PDF

for %%F in (*.pdf) do if not defined PDF_FILE set "PDF_FILE=%%~fF"
if defined PDF_FILE goto :FOUND_PDF

echo [BRAK PLIKU PDF] Wrzuc plik PDF do tego samego folderu co START_OCR_AUTO.bat
echo albo przeciagnij plik PDF myszka na ikone START_OCR_AUTO.bat.
pause
exit /b 1

:FOUND_PDF
echo Plik PDF: !PDF_FILE!
echo.

if /i "!HW_PROFILE!"=="GPU_VL" goto :MENU_GPU_VL
goto :MENU_CPU_REC

:MENU_GPU_VL
echo Wybierz tryb pracy:
echo   [1] ZALECANE: Szybki test 1 strony - MAX JAKOSC PaddleOCR-VL na GPU
echo   [2] ZALECANE: Pelny OCR calej ksiazki - MAX JAKOSC PaddleOCR-VL na GPU
echo   [3] Pelny OCR calej ksiazki - TURBO GPU PP-OCR - kilka minut
echo   [4] Pelny OCR calej ksiazki - Tryb CPU PP-OCR - !HW_THREADS! watkow
echo.
choice /c 1234 /m "Wybierz 1, 2, 3 lub 4"
if errorlevel 4 goto :OPT_CPU_FULL
if errorlevel 3 goto :OPT_GPU_TURBO
if errorlevel 2 goto :OPT_GPU_VL_FULL
goto :OPT_GPU_VL_TEST

:MENU_CPU_REC
echo Wybierz tryb pracy:
echo   [1] ZALECANE: Szybki test 1 strony - PP-OCR na CPU - !HW_THREADS! watkow
echo   [2] ZALECANE: Pelny OCR calej ksiazki - PP-OCR na CPU - !HW_THREADS! watkow
echo   [3] Zaawansowane: Wymus MAX JAKOSC PaddleOCR-VL na GPU - niezalecane na tym sprzecie
echo.
choice /c 123 /m "Wybierz 1, 2 lub 3"
if errorlevel 3 goto :OPT_GPU_VL_FULL
if errorlevel 2 goto :OPT_CPU_FULL
goto :OPT_CPU_TEST

:OPT_GPU_VL_TEST
set "RUN_ENGINE=gpu"
set "RUN_MODE=vl"
set "RUN_TEST=1"
goto :ASK_FOOTNOTES

:OPT_GPU_VL_FULL
set "RUN_ENGINE=gpu"
set "RUN_MODE=vl"
set "RUN_TEST=0"
goto :ASK_FOOTNOTES

:OPT_GPU_TURBO
set "RUN_ENGINE=gpu"
set "RUN_MODE=turbo"
set "RUN_TEST=0"
goto :ASK_FOOTNOTES

:OPT_CPU_TEST
set "RUN_ENGINE=cpu"
set "RUN_MODE=cpu"
set "RUN_TEST=1"
goto :ASK_FOOTNOTES

:OPT_CPU_FULL
set "RUN_ENGINE=cpu"
set "RUN_MODE=cpu"
set "RUN_TEST=0"
goto :ASK_FOOTNOTES

:ASK_FOOTNOTES
echo.
echo Gdzie umiescic przypisy?
echo   [1] Na dole strony - jak w ksiazce
echo   [2] Na koncu pliku jako klikalne lacza z powrotem
echo.
set "FN_MODE=bottom"
choice /c 12 /m "Wybierz 1 lub 2"
if errorlevel 2 set "FN_MODE=end"

:PREPARE_VENV
if /i "!RUN_ENGINE!"=="gpu" goto :SETUP_GPU_VENV
goto :SETUP_CPU_VENV

:SETUP_GPU_VENV
set "VENV_DIR=%~dp0.venv_ocr_gpu"
if not exist "!VENV_DIR!\Scripts\python.exe" if exist "%~dp0.venv_rtx3060ti\Scripts\python.exe" set "VENV_DIR=%~dp0.venv_rtx3060ti"
set "VENV_PY=!VENV_DIR!\Scripts\python.exe"
if exist "!VENV_DIR!\.installed_ok" goto :RUN_OCR

if not exist "!VENV_PY!" echo [1/3] Tworzenie srodowiska GPU .venv_ocr_gpu ...
if not exist "!VENV_PY!" !PY_CMD! -m venv "!VENV_DIR!"
if errorlevel 1 goto :VENV_ERROR

echo [2/3] Aktualizacja pip ...
"!VENV_PY!" -m pip install --upgrade pip

echo [3/3] Instalacja pakietow GPU CUDA 12.6 z requirements_gpu.txt ...
"!VENV_PY!" -m pip install paddlepaddle-gpu -i https://www.paddlepaddle.org.cn/packages/stable/cu126/
if errorlevel 1 goto :PIP_ERROR

"!VENV_PY!" -m pip install -U -r "%~dp0requirements_gpu.txt"
if errorlevel 1 goto :PIP_ERROR

echo ok> "!VENV_DIR!\.installed_ok"
echo Instalacja GPU zakonczona pomyslnie!
echo.
goto :RUN_OCR

:SETUP_CPU_VENV
set "VENV_DIR=%~dp0.venv_ocr_cpu"
if not exist "!VENV_DIR!\Scripts\python.exe" if exist "%~dp0.venv_ryzen\Scripts\python.exe" set "VENV_DIR=%~dp0.venv_ryzen"
set "VENV_PY=!VENV_DIR!\Scripts\python.exe"
if exist "!VENV_DIR!\.installed_ok" goto :RUN_OCR

if not exist "!VENV_PY!" echo [1/3] Tworzenie lekkiego srodowiska CPU .venv_ocr_cpu ...
if not exist "!VENV_PY!" !PY_CMD! -m venv "!VENV_DIR!"
if errorlevel 1 goto :VENV_ERROR

echo [2/3] Aktualizacja pip ...
"!VENV_PY!" -m pip install --upgrade pip

echo [3/3] Instalacja pakietow CPU z requirements_cpu.txt ...
"!VENV_PY!" -m pip install paddlepaddle
if errorlevel 1 goto :PIP_ERROR

"!VENV_PY!" -m pip install -U -r "%~dp0requirements_cpu.txt"
if errorlevel 1 goto :PIP_ERROR

echo ok> "!VENV_DIR!\.installed_ok"
echo Instalacja CPU zakonczona pomyslnie!
echo.
goto :RUN_OCR

:RUN_OCR
"!VENV_PY!" -c "import spylls" >nul 2>&1
if errorlevel 1 echo [INFO] Doinstalowywanie lekkiego modulu slownika PL spylls ...
if errorlevel 1 "!VENV_PY!" -m pip install spylls

if "!RUN_TEST!"=="1" goto :DO_TEST_RUN

echo.
echo Start pelnego OCR. Kazda strona zapisuje sie od razu - mozesz przerwac Ctrl+C i wznowic pozniej.
echo.
"!VENV_PY!" "%~dp0ocr_silnik.py" --run "!PDF_FILE!" --mode !RUN_MODE! --threads !HW_THREADS! --footnotes !FN_MODE!
goto :DONE

:DO_TEST_RUN
set "TEST_PAGE=154"
set /p "TEST_PAGE=Podaj numer strony do testu [Enter = 154]: "
echo.
"!VENV_PY!" "%~dp0ocr_silnik.py" --run "!PDF_FILE!" --mode !RUN_MODE! --threads !HW_THREADS! --footnotes !FN_MODE! --start !TEST_PAGE! --end !TEST_PAGE! -o "%~dp0test_!RUN_MODE!_str_!TEST_PAGE!.md"
goto :DONE

:MISSING_PY
echo [BLAD] Brak pliku ocr_silnik.py w tym folderze. Rozpakuj cale archiwum ZIP!
pause
exit /b 1

:PROBE_ERROR
echo [BLAD] Nie udalo sie wykryc sprzetu.
pause
exit /b 1

:VENV_ERROR
echo [BLAD] Nie udalo sie utworzyc srodowiska Python venv.
pause
exit /b 1

:PIP_ERROR
echo [BLAD] Instalacja pakietow nie powiodla sie. Sprawdz internet i wersje Pythona 3.10-3.12.
pause
exit /b 1

:DONE
echo.
pause
exit /b 0
