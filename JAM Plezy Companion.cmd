@echo off
setlocal
where uv.exe >nul 2>&1
if not errorlevel 1 (
    for /f "usebackq delims=" %%P in (`uv python find --no-project ">=3.10"`) do if exist "%%~dpPpythonw.exe" (
        start "" "%%~dpPpythonw.exe" -B "%~dp0App\editor.py" %*
        exit /b 0
    )
)
where pyw.exe >nul 2>&1
if not errorlevel 1 (
    start "" pyw.exe -3 -B "%~dp0App\editor.py" %*
    exit /b 0
)
for /f "delims=" %%P in ('where pythonw.exe 2^>nul') do (
    start "" "%%P" -B "%~dp0App\editor.py" %*
    exit /b 0
)
echo Python 3.10 or newer with Tcl/Tk is required.
pause
exit /b 1
