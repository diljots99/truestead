@echo off
rem Runs the whole local stack (database, backend, frontend). Usage: dev.cmd [database]
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0backend\tools\dev-stack.ps1" %*
