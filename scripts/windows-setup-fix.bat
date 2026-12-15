@echo off
REM Shared helpers are regular packages; no symbolic-link workaround is needed.
setlocal
pushd "%~dp0.." || exit /b 1
py -m pip install .
set "install_result=%errorlevel%"
popd
exit /b %install_result%