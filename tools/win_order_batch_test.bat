@echo off
setlocal EnableExtensions

set "BASE=%~dp0"
set "EXE="

pushd "%BASE%" >nul 2>nul
for %%F in (*.exe) do if not defined EXE set "EXE=%%~fF"
popd >nul 2>nul
if defined EXE goto found_exe

pushd "%BASE%..\dist_py38" >nul 2>nul
for /d %%D in (*) do for %%F in ("%%~fD\*.exe") do if not defined EXE if exist "%%~fF" set "EXE=%%~fF"
popd >nul 2>nul
if defined EXE goto found_exe

pushd "%BASE%..\dist" >nul 2>nul
for /d %%D in (*) do for %%F in ("%%~fD\*.exe") do if not defined EXE if exist "%%~fF" set "EXE=%%~fF"
popd >nul 2>nul
if defined EXE goto found_exe

echo [FAIL] Cannot find packaged EXE.
echo Put this BAT file in the same folder as the EXE, or run it from the project tools folder.
exit /b 2

:found_exe
set "OUT=%TEMP%\MedicalRecordAssistantOrder50"
if not exist "%OUT%" mkdir "%OUT%"

echo [INFO] EXE: %EXE%
echo [INFO] Output: %OUT%
echo [INFO] Running 50-scenario order-paste batch test...
"%EXE%" --order-batch-test --order-output "%OUT%" > "%OUT%\order_console.txt" 2>&1
set "CODE=%ERRORLEVEL%"

type "%OUT%\order_console.txt"

if "%CODE%"=="0" goto pass
echo [FAIL] Order batch test failed. Exit code: %CODE%
echo [INFO] Console log: %OUT%\order_console.txt
exit /b %CODE%

:pass
echo [PASS] Order batch test succeeded.
echo [INFO] Report: %OUT%\order_50_report.md
echo [INFO] JSON: %OUT%\order_50_report.json
echo [INFO] Word: %OUT%\order_50_report.docx
exit /b 0
