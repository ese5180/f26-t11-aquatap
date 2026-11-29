@echo off
setlocal
title AquaTap Live
if exist "%ProgramFiles%\nodejs\node.exe" (
  "%ProgramFiles%\nodejs\node.exe" "%~dp0server.mjs" --open
) else (
  where node >nul 2>nul
  if errorlevel 1 (
    echo Node.js is required. Install Node.js, then open this launcher again.
  ) else (
    node "%~dp0server.mjs" --open
  )
)
pause
