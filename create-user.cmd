@echo off
rem Creates an owner + Django superuser. Usage: create-user.cmd you@example.com [database] ["Your name"]
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0backend\tools\create-user.ps1" %*
