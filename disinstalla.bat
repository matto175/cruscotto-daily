@echo off
rem Cruscotto Daily | disinstallazione per Windows
setlocal DisableDelayedExpansion
pushd "%~dp0" 2>nul
if not exist "installa.bat" (
  echo Estrai prima tutto lo zip, poi apri disinstalla.bat dalla cartella estratta.
  pause
  exit /b 1
)
call installa.bat rimuovi
