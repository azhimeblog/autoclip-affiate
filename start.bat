@echo off
title SORADADAUTO
chcp 65001 >nul
cd /d "%~dp0"
if not defined AC_NOBROWSER start "" http://127.0.0.1:5177
python app.py
