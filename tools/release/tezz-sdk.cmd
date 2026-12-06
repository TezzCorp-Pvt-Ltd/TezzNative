@echo off
setlocal
set "TEZZ_SDK_ROOT=%~dp0.."
if "%~1"=="--version" goto version
if "%~1"=="-V" goto version
if "%~1"=="version" goto version
:dispatch
for %%c in (serve server run check fmt lint buildexe buildir ir abidump abiverify cheader pyext packgen lsp) do if /i "%~1"=="%%c" goto compiler
"%~dp0tezzc.exe" run --bc "%TEZZ_SDK_ROOT%\tools\tezz.tn" -- %* --tezzc "%~dp0tezzc.exe" --sdk-root "%TEZZ_SDK_ROOT%"
exit /b %errorlevel%
:compiler
"%~dp0tezzc.exe" %*
exit /b %errorlevel%
:version
if exist "%TEZZ_SDK_ROOT%\version.json" for /f "usebackq tokens=1,2 delims=:, " %%A in ("%TEZZ_SDK_ROOT%\version.json") do (
  if "%%~A"=="version" if not "%%~B"=="" (
    echo tezz %%~B
    exit /b 0
  )
)
goto dispatch
