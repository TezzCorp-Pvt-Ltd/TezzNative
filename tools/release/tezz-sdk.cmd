@echo off
setlocal
set "TEZZ_SDK_ROOT=%~dp0.."
for %%c in (serve server run check fmt lint buildexe buildir ir abidump abiverify cheader pyext packgen lsp) do if /i "%~1"=="%%c" goto compiler
"%~dp0tezzc.exe" run --bc "%TEZZ_SDK_ROOT%\tools\tezz.tn" -- %* --tezzc "%~dp0tezzc.exe" --sdk-root "%TEZZ_SDK_ROOT%"
exit /b %errorlevel%
:compiler
"%~dp0tezzc.exe" %*
exit /b %errorlevel%
