@echo off
:: DOT Price Bot — Windows launcher
:: Make sure .env is configured before running.

cd /d "%~dp0"
python bot.py
pause
