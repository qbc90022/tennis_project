@echo off
setlocal
set "TCL_LIBRARY=%USERPROFILE%\anaconda3\envs\tennis_PY311\Library\lib\tcl8.6"
set "TK_LIBRARY=%USERPROFILE%\anaconda3\envs\tennis_PY311\Library\lib\tk8.6"
set "PYTHONPATH=%~dp0..\.venv\Lib\site-packages"
set "PYTHONUTF8=1"
set "PY=%USERPROFILE%\anaconda3\envs\tennis_PY311\python.exe"
set "PATH=%USERPROFILE%\anaconda3\envs\tennis_PY311\Library\bin;%PATH%"
"%PY%" "%~dp0review.py"
if errorlevel 1 pause
