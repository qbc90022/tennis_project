@echo off
setlocal
set "TCL_LIBRARY=%USERPROFILE%\anaconda3\envs\tennis_PY311\Library\lib\tcl8.6"
set "TK_LIBRARY=%USERPROFILE%\anaconda3\envs\tennis_PY311\Library\lib\tk8.6"
set "PYTHONPATH=%~dp0..\.venv\Lib\site-packages"
set "PYTHONUTF8=1"
set "PY=%USERPROFILE%\anaconda3\envs\tennis_PY311\python.exe"
if "%~1"=="" goto choose
"%PY%" "%~dp0stroke.py" %*
if errorlevel 1 exit /b 1
exit /b 0
:choose
choice /C 12 /M "1 Full court, 2 Single player"
set "MODE=court"
if errorlevel 2 set "MODE=solo"
"%PY%" "%~dp0stroke.py" --mode %MODE%
pause

