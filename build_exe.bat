@echo off
REM Builds Mycroft.exe (a folder: dist\Mycroft\Mycroft.exe)
REM   build_exe.bat debug   -> with a black console window (to SEE errors)
REM   build_exe.bat         -> final version, no console window
setlocal
cd /d "%~dp0"
set MODE=--windowed
if /i "%1"=="debug" set MODE=--console

call venv\Scripts\activate
python -m pip install pyinstaller

pyinstaller --noconfirm --clean --onedir %MODE% --name Mycroft ^
  --icon assets\mycroft.ico ^
  --collect-all faster_whisper --collect-all ctranslate2 --collect-all onnxruntime ^
  --collect-all openwakeword --collect-all vosk --collect-all sounddevice ^
  --collect-all pycaw --collect-all comtypes --collect-all pywinauto ^
  --collect-all screen_brightness_control --collect-all ddgs ^
  --hidden-import win32timezone --hidden-import pythoncom ^
  main.py

echo.
echo Finished. Start it with: dist\Mycroft\Mycroft.exe
pause
