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
set "OUT=%TEMP%\MedicalRecordAssistantQuickPaste50"
if not exist "%OUT%" mkdir "%OUT%"

echo [INFO] EXE: %EXE%
echo [INFO] Output: %OUT%
echo [INFO] Running 50-scenario quick-paste batch test...
"%EXE%" --quick-paste-batch-test --quick-paste-output "%OUT%" > "%OUT%\quick_paste_console.txt" 2>&1
set "CODE=%ERRORLEVEL%"

type "%OUT%\quick_paste_console.txt"

if "%CODE%"=="0" goto pass
echo [FAIL] Quick-paste batch test failed. Exit code: %CODE%
echo [INFO] Console log: %OUT%\quick_paste_console.txt
exit /b %CODE%

:pass
echo [PASS] Quick-paste batch test succeeded.
echo [INFO] Report: %OUT%\quick_paste_50_report.md
echo [INFO] JSON: %OUT%\quick_paste_50_report.json
echo [INFO] Word: %OUT%\quick_paste_50_report.docx
exit /b 0
