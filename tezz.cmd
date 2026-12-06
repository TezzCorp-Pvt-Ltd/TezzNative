@echo off
setlocal EnableExtensions DisableDelayedExpansion

set "ROOT=%~dp0"
if "%ROOT:~-1%"=="\" set "ROOT=%ROOT:~0,-1%"
if "%~1"=="--version" goto version
if "%~1"=="-V" goto version
if "%~1"=="version" goto version

:compiler
set "TEZZC_ENV=%TEZZC%"
set "TEZZC="
set "FALLBACK="
set "PROBE=%ROOT%\TEZZ\tools\probes\tls_connect_ex_probe.tn"

call :select_compiler
if not defined TEZZC if exist "%ROOT%\TEZZC\tools\build_core_strict.ps1" (
  echo tezz: bootstrapping compiler from source...
  powershell -ExecutionPolicy Bypass -File "%ROOT%\TEZZC\tools\build_core_strict.ps1" >nul 2>nul
  call :select_compiler
)
if not defined TEZZC set "TEZZC=%FALLBACK%"
if not defined TEZZC (
  echo tezz: compiler not found ^(expected TEZZC\tezzc.exe, a source build via TEZZC\tools\build_core_strict.ps1, or PATH tezzc.exe^).
  exit /b 1
)

set "TEZZ_SDK_ROOT=%ROOT%"
if /i "%~1"=="serve" goto serve
if /i "%~1"=="server" goto serve
set "TOOL=%ROOT%\TEZZ\tools\tezz.tn"
if not exist "%TOOL%" (
  echo tezz: TEZZ\tools\tezz.tn not found next to launcher.
  exit /b 1
)
set "PATH=%ROOT%\TEZZC;%ROOT%\TEZZC\bin;%ROOT%\TEZZC\build;%ROOT%\bin;%ROOT%\build;%ROOT%;%PATH%"
"%TEZZC%" run --bc "%TOOL%" -- %* --tezzc "%TEZZC%" --sdk-root "%ROOT%"
exit /b %ERRORLEVEL%

:serve
"%TEZZC%" %*
exit /b %ERRORLEVEL%

:select_compiler
for %%P in (
  "%TEZZC_ENV%"
  "%ROOT%\TEZZC\tezzc.exe"
  "%ROOT%\TEZZC\bin\tezzc.exe"
  "%ROOT%\TEZZC\bin\tezzc-windows-x64.exe"
  "%ROOT%\TEZZC\build\tezzc.exe"
  "%ROOT%\ci\bootstrap\tezzc-windows-x64.exe"
  "%ROOT%\bin\tezzc.exe"
  "%ROOT%\bin\tezzc-windows-x64.exe"
  "%ROOT%\build\tezzc.exe"
  "%ROOT%\tezzc.exe"
) do if not defined TEZZC (
  set "CANDIDATE=%%~P"
  call :try_compiler
)
if not defined TEZZC for %%N in (tezzc.exe tezzc-windows-x64.exe) do if not defined TEZZC (
  for /f "delims=" %%P in ('where %%N 2^>nul') do if not defined TEZZC (
    set "CANDIDATE=%%P"
    call :try_compiler
  )
)
exit /b 0

:version
if exist "%ROOT%\version.json" for /f "usebackq tokens=1,2 delims=:, " %%A in ("%ROOT%\version.json") do (
  if "%%~A"=="version" if not "%%~B"=="" (
    echo tezz %%~B
    exit /b 0
  )
)
goto compiler

:try_compiler
if not defined CANDIDATE exit /b 0
if not exist "%CANDIDATE%" exit /b 0
if not defined FALLBACK set "FALLBACK=%CANDIDATE%"
if not exist "%PROBE%" (
  set "TEZZC=%CANDIDATE%"
  exit /b 0
)
for /f "delims=" %%V in ('""%CANDIDATE%" --launcher-capabilities 2^>nul"') do if "%%V"=="tezzc-launcher-v1" set "TEZZC=%CANDIDATE%"
if defined TEZZC exit /b 0
"%CANDIDATE%" check "%PROBE%" >nul 2>nul
if not errorlevel 1 set "TEZZC=%CANDIDATE%"
exit /b 0
