@echo off
rem Membuat dist\LankaH - Chess Trainer.exe. Jalankan di Windows dengan Python 3 terpasang.
cd /d "%~dp0"
python -m pip install pyinstaller PySide6 chess zstandard || goto :fail
python -m PyInstaller --noconfirm --clean --windowed --onefile ^
  --name "LankaH - Chess Trainer" --icon lankeshwara.ico LankaH.py || goto :fail
copy /y openings.json dist\
if not exist dist\puzzles.db copy puzzles.db dist\
xcopy /e /i /y coach dist\coach
copy /y Lankeshwara-avx2.exe dist\
copy /y LICENSE dist\
copy /y THIRD_PARTY_NOTICES.md dist\
copy /y Lankeshwara-main\LICENSE dist\LICENSE-Lankeshwara.txt
echo Selesai. Hasilnya ada di folder dist.
pause
exit /b 0
:fail
echo Build gagal.
pause
exit /b 1
