@echo off
rem Builds dist\LeafNote.exe (single-file, windowed).
call .venv\Scripts\activate
flet pack main.py ^
  --name LeafNote ^
  --product-name "Leaf Note" ^
  --product-version 0.1.0 ^
  --file-version 0.1.0.0 ^
  -y