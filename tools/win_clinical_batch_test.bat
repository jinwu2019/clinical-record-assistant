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
set "OUT=%TEMP%\MedicalRecordAssistantClinicalBatch"
if not exist "%OUT%" mkdir "%OUT%"

echo [INFO] EXE: %EXE%
echo [INFO] Output: %OUT%
echo [INFO] Running 10-scenario clinical batch test...
"%EXE%" --clinical-batch-test --clinical-batch-output "%OUT%" > "%OUT%\clinical_batch_console.txt" 2>&1
set "CODE=%ERRORLEVEL%"

type "%OUT%\clinical_batch_console.txt"

if "%CODE%"=="0" goto pass
echo [FAIL] Clinical batch test failed. Exit code: %CODE%
echo [INFO] Console log: %OUT%\clinical_batch_console.txt
exit /b %CODE%

:pass
echo [PASS] Clinical batch test succeeded.
echo [INFO] Report: %OUT%\clinical_batch_report.md
echo [INFO] JSON: %OUT%\clinical_batch_report.json
echo [INFO] Word: %OUT%\clinical_batch_report.docx
exit /b 0
