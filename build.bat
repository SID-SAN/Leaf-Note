@echo off
rem Builds dist\LeafNote.exe (single-file, windowed) and copies it to releases\.
if exist .venv\Scripts\activate.bat call .venv\Scripts\activate.bat
flet pack main.py --name LeafNote --icon assets\icon.ico -y
if not exist releases mkdir releases
copy /y dist\LeafNote.exe releases\LeafNote.exe