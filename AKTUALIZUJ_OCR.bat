@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion
cd /d "%~dp0"

echo ============================================================
echo   AKTUALIZACJA SILNIKA OCR (PaddleOCR / PaddlePaddle)
echo ============================================================
echo.

REM --- 1. Wyszukanie zainstalowanych srodowisk w tym folderze ---
set "FOUND_ANY=0"
set "ENV_GPU="
set "ENV_CPU="

if exist "%~dp0.venv_ocr_gpu\Scripts\python.exe" set "ENV_GPU=%~dp0.venv_ocr_gpu"
if not defined ENV_GPU if exist "%~dp0.venv_rtx3060ti\Scripts\python.exe" set "ENV_GPU=%~dp0.venv_rtx3060ti"

if exist "%~dp0.venv_ocr_cpu\Scripts\python.exe" set "ENV_CPU=%~dp0.venv_ocr_cpu"
if not defined ENV_CPU if exist "%~dp0.venv_ryzen\Scripts\python.exe" set "ENV_CPU=%~dp0.venv_ryzen"
if not defined ENV_CPU if exist "%~dp0.venv_ocr\Scripts\python.exe" set "ENV_CPU=%~dp0.venv_ocr"

if defined ENV_GPU set "FOUND_ANY=1"
if defined ENV_CPU set "FOUND_ANY=1"

if "!FOUND_ANY!"=="0" goto :NO_ENV_FOUND

echo Wykryte srodowiska w tym folderze:
if defined ENV_GPU echo   - GPU: !ENV_GPU!
if defined ENV_CPU echo   - CPU: !ENV_CPU!
echo.
echo Wybierz sposob aktualizacji:
echo   [1] ZALECANE: Oficjalna stabilna aktualizacja z PyPI - najnowsze wydania PaddleOCR
echo   [2] Wersja rozwojowa prosto z GitHuba - PaddlePaddle/PaddleOCR - wymaga programu git
echo   [3] Anuluj
echo.
choice /c 123 /m "Wybierz 1, 2 lub 3"
if errorlevel 3 goto :CANCELLED
if errorlevel 2 goto :MODE_GITHUB
goto :MODE_PYPI

:MODE_PYPI
set "UPD_SRC=pypi"
goto :DO_UPDATES

:MODE_GITHUB
where git >nul 2>&1
if errorlevel 1 goto :NO_GIT
set "UPD_SRC=github"
goto :DO_UPDATES

:DO_UPDATES
set "HAD_ERROR=0"

if not defined ENV_GPU goto :SKIP_GPU
echo.
echo ------------------------------------------------------------
echo [GPU] Aktualizacja srodowiska: !ENV_GPU!
echo ------------------------------------------------------------
set "VENV_PY=!ENV_GPU!\Scripts\python.exe"
"!VENV_PY!" -m pip install --upgrade pip
"!VENV_PY!" -m pip install --upgrade paddlepaddle-gpu -i https://www.paddlepaddle.org.cn/packages/stable/cu126/
if errorlevel 1 set "HAD_ERROR=1"
if /i "!UPD_SRC!"=="pypi" goto :GPU_PYPI
goto :GPU_GITHUB

:GPU_PYPI
if exist "%~dp0requirements_gpu.txt" "!VENV_PY!" -m pip install --upgrade -r "%~dp0requirements_gpu.txt"
if not exist "%~dp0requirements_gpu.txt" "!VENV_PY!" -m pip install --upgrade "paddleocr[doc-parser]" pypdfium2 opencv-python-headless markdown spylls
if errorlevel 1 set "HAD_ERROR=1"
goto :GPU_DONE

:GPU_GITHUB
"!VENV_PY!" -m pip install --upgrade "git+https://github.com/PaddlePaddle/PaddleOCR.git"
if errorlevel 1 set "HAD_ERROR=1"
"!VENV_PY!" -m pip install --upgrade pypdfium2 opencv-python-headless markdown spylls
if errorlevel 1 set "HAD_ERROR=1"
goto :GPU_DONE

:GPU_DONE
echo [GPU] Aktualne wersje pakietow:
"!VENV_PY!" -c "import paddle, paddleocr; print('  paddlepaddle:', paddle.__version__, '| paddleocr:', paddleocr.__version__)"
echo ok> "!ENV_GPU!\.installed_ok"

:SKIP_GPU
if not defined ENV_CPU goto :SKIP_CPU
echo.
echo ------------------------------------------------------------
echo [CPU] Aktualizacja srodowiska: !ENV_CPU!
echo ------------------------------------------------------------
set "VENV_PY=!ENV_CPU!\Scripts\python.exe"
"!VENV_PY!" -m pip install --upgrade pip
"!VENV_PY!" -m pip install --upgrade paddlepaddle
if errorlevel 1 set "HAD_ERROR=1"
if /i "!UPD_SRC!"=="pypi" goto :CPU_PYPI
goto :CPU_GITHUB

:CPU_PYPI
if exist "%~dp0requirements_cpu.txt" "!VENV_PY!" -m pip install --upgrade -r "%~dp0requirements_cpu.txt"
if not exist "%~dp0requirements_cpu.txt" "!VENV_PY!" -m pip install --upgrade paddleocr pypdfium2 opencv-python-headless markdown spylls
if errorlevel 1 set "HAD_ERROR=1"
goto :CPU_DONE

:CPU_GITHUB
"!VENV_PY!" -m pip install --upgrade "git+https://github.com/PaddlePaddle/PaddleOCR.git"
if errorlevel 1 set "HAD_ERROR=1"
"!VENV_PY!" -m pip install --upgrade pypdfium2 opencv-python-headless markdown spylls
if errorlevel 1 set "HAD_ERROR=1"
goto :CPU_DONE

:CPU_DONE
echo [CPU] Aktualne wersje pakietow:
"!VENV_PY!" -c "import paddle, paddleocr; print('  paddlepaddle:', paddle.__version__, '| paddleocr:', paddleocr.__version__)"
echo ok> "!ENV_CPU!\.installed_ok"

:SKIP_CPU
echo.
if "!HAD_ERROR!"=="1" goto :DONE_WITH_WARN
echo ============================================================
echo   AKTUALIZACJA ZAKONCZONA POMYSLNIE!
echo   Przy kolejnym uruchomieniu OCR uzyje najnowszych wersji.
echo ============================================================
goto :END

:DONE_WITH_WARN
echo ============================================================
echo   AKTUALIZACJA ZAKONCZONA Z OSTRZEZENIAMI - sprawdz komunikaty wyzej.
echo ============================================================
goto :END

:NO_ENV_FOUND
echo [INFO] Nie znaleziono jeszcze zadnego zainstalowanego srodowiska OCR w tym folderze.
echo Uruchom najpierw START_OCR_AUTO.bat, ktory automatycznie zainstaluje najnowsze wersje.
goto :END

:NO_GIT
echo [BRAK GIT] Do aktualizacji prosto z GitHuba potrzebny jest program Git.
echo Zainstaluj Git z https://git-scm.com/ albo wybierz opcje [1] Oficjalna aktualizacja z PyPI.
goto :END

:CANCELLED
echo Anulowano aktualizacje.
goto :END

:END
echo.
pause
exit /b 0
