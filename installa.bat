@echo off
rem Cruscotto Daily | installatore per Windows (doppio clic). Solo caratteri ASCII: cmd.exe non legge l'UTF-8.
rem Con l'argomento "rimuovi" (disinstalla.bat) toglie il programma.
setlocal EnableExtensions DisableDelayedExpansion
title Cruscotto Daily
pushd "%~dp0" 2>nul
if not exist "installa_windows.py" goto :manca
if not exist "server.py" goto :manca

set "PY="
call :prova py -3
if not defined PY call :prova python
if not defined PY call :prova python3
rem percorsi passati in una variabile: "call" altererebbe quelli con il segno di percentuale
set "CAND=%LOCALAPPDATA%\Python\bin\python.exe"
if not defined PY call :provafile
set "DOVE=%LOCALAPPDATA%\Programs\Python"
if not defined PY call :cerca
set "DOVE=%ProgramFiles%"
if not defined PY call :cerca
set "DOVE=%SystemDrive%\."
if not defined PY call :cerca
if not defined PY goto :nopython

if /i "%~1"=="rimuovi" goto :rimuovi
%PY% installa_windows.py
if not "%ERRORLEVEL%"=="0" goto :errore
rem l'avvio automatico si scrive da qui: il Python del Microsoft Store avrebbe una copia privata del registro
if not exist "%USERPROFILE%\dai-tools\cruscotto\avvio.reg" goto :senzaavvio
reg import "%USERPROFILE%\dai-tools\cruscotto\avvio.reg" >nul 2>&1
if errorlevel 1 goto :senzaavvio
echo Avvio automatico impostato.
echo.
echo Fatto.
goto :fine

:senzaavvio
rem una voce vecchia punterebbe a un altro Python: si toglie
reg delete "HKCU\Software\Microsoft\Windows\CurrentVersion\Run" /v CruscottoDaily /f >nul 2>&1
echo ATTENZIONE: avvio automatico non impostato. Il cruscotto funziona, ma dopo un riavvio va rilanciato installa.bat.
goto :fine

:rimuovi
%PY% installa_windows.py --rimuovi
if not "%ERRORLEVEL%"=="0" goto :errore
reg query "HKCU\Software\Microsoft\Windows\CurrentVersion\Run" /v CruscottoDaily >nul 2>&1
if errorlevel 1 goto :fine
reg delete "HKCU\Software\Microsoft\Windows\CurrentVersion\Run" /v CruscottoDaily /f >nul 2>&1
if errorlevel 1 echo ATTENZIONE: avvio automatico non tolto. Toglilo da Gestione attivita', scheda App di avvio.
goto :fine

:cerca
rem cartelle Python3xx dentro DOVE
for /f "delims=" %%D in ('dir /b /ad /o-n "%DOVE%\Python3*" 2^>nul') do (
  set "CAND=%DOVE%\%%D\python.exe"
  if not defined PY call :provafile
)
exit /b 0

:provafile
if not exist "%CAND%" exit /b 0
"%CAND%" -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)" >nul 2>&1
if "%ERRORLEVEL%"=="0" set PY="%CAND%"
exit /b 0

:prova
rem il finto "python" che apre il Microsoft Store non supera questa prova
%* -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)" >nul 2>&1
if "%ERRORLEVEL%"=="0" set PY=%*
exit /b 0

:manca
echo Mancano dei file. Se hai aperto lo zip con un doppio clic, prima estrailo:
echo tasto destro sullo zip, "Estrai tutto", poi apri installa.bat dalla cartella estratta.
goto :errore

:nopython
echo Serve Python 3.8 o successivo, e non lo trovo.
echo 1. Scaricalo da https://www.python.org/downloads/windows/
echo 2. Se compare la casella "Add python.exe to PATH", spuntala
echo 3. Poi riapri installa.bat
goto :errore

:errore
echo.
echo Operazione NON completata.
popd
if not defined CRUSCOTTO_SENZA_PAUSA pause
exit /b 1

:fine
popd
if not defined CRUSCOTTO_SENZA_PAUSA pause
exit /b 0
