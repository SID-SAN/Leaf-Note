@echo off
rem Builds the Android APK into releases\android, outside build\ (which flet pack wipes).
if exist .venv\Scripts\activate.bat call .venv\Scripts\activate.bat
flet build apk --project leafnote --org com.sid --product "Leaf Note" --arch arm64-v8a -o releases\android --yes -v --exclude releases dist || exit /b 1