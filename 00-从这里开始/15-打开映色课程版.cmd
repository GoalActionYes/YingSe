@echo off
chcp 65001 >nul
setlocal
for %%I in ("%~dp0..") do set "ROOT=%%~fI"
set "PY=%ROOT%\.tools\adaptive-env\Scripts\python.exe"
if not exist "%PY%" (
  echo 尚未准备课程候选的 Python 环境。请查看 docs\OLD13_COURSE_MONOCHROME.md。
  pause
  exit /b 1
)
set "PYTHONUTF8=1"
set "PYTHONPATH=%ROOT%;%ROOT%\experimental\adaptive-reference-20261113;%ROOT%\.tools\tf-convert-env\Lib\site-packages"
"%PY%" "%ROOT%\experimental\adaptive-reference-20261113\launch_spatial_workbench.py" --monochrome-reference %*
if errorlevel 1 (
  pause
  exit /b 1
)
