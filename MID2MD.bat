@echo off
rem MID2MD - arrastador para Windows.
rem Arraste para cima deste .bat:
rem   um .mid                 -> arranjo Mega Drive
rem   varios .mid             -> selecao dos melhores instrumentos
rem   .mid(s) + um .mp3       -> MIDI(s) com MP3 guia
rem   um .mp3/.wav            -> transcreve (Basic Pitch) e arranja
setlocal enabledelayedexpansion
set "AQUI=%~dp0"
set "MIDIS="
set "GUIA="
set "AUDIO="
set "PRIMEIRO="
for %%F in (%*) do (
  set "EXT=%%~xF"
  if /i "!EXT!"==".mid" set "MIDIS=!MIDIS! "%%~F""
  if /i "!EXT!"==".midi" set "MIDIS=!MIDIS! "%%~F""
  if /i "!EXT!"==".mp3" if defined MIDIS (set "GUIA=--mp3 "%%~F"") else (set "AUDIO="%%~F"")
  if /i "!EXT!"==".wav" if defined MIDIS (set "GUIA=--mp3 "%%~F"") else (set "AUDIO="%%~F"")
  if not defined PRIMEIRO set "PRIMEIRO=%%~F"
)
if not defined PRIMEIRO (
  echo Arraste um ou varios arquivos .mid, ou um .mp3, para cima deste .bat.
  pause
  exit /b 1
)
for %%F in ("%PRIMEIRO%") do set "NOME=%%~nF"
for %%F in ("%PRIMEIRO%") do set "PASTA=%%~dpF"
set "SAIDA=%PASTA%%NOME%-mid2md"
where py >nul 2>nul
if %errorlevel%==0 (set "PY=py") else (set "PY=python")
if defined MIDIS (
  %PY% "%AQUI%mid2md.pyz" %MIDIS% -o "%SAIDA%" %GUIA%
) else (
  %PY% "%AQUI%mid2md.pyz" %AUDIO% -o "%SAIDA%"
)
echo.
echo Pronto. Arquivos gerados em: %SAIDA% (exports .wav/.mp3/.flac incluidos)
pause
