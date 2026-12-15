@echo off
rem Builds dist\DesktopPet.exe - a single file that runs without Python installed.
rem All pets under assets\pets are bundled; the pet shown is chosen in settings ("pet").
cd /d "%~dp0"
python -m pip install --quiet pyside6 pyinstaller
python -m PyInstaller --noconfirm --clean --onefile --windowed --name DesktopPet ^
  --icon assets\pets\white_cat\icon.ico ^
  --add-data "assets\pets;assets\pets" ^
  --exclude-module PySide6.QtNetwork --exclude-module PySide6.QtQml --exclude-module PySide6.QtQuick ^
  --exclude-module PySide6.QtWebEngineCore --exclude-module PySide6.QtMultimedia --exclude-module PySide6.Qt3DCore ^
  --exclude-module PySide6.QtPdf --exclude-module PySide6.QtCharts --exclude-module PySide6.QtDataVisualization ^
  --exclude-module tkinter --exclude-module numpy --exclude-module scipy --exclude-module PIL ^
  DesktopPet.pyw
if exist build rmdir /s /q build
echo.
echo Done: dist\DesktopPet.exe
