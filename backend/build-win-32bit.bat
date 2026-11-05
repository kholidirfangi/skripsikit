@echo off
setlocal enabledelayedexpansion
REM Build khusus Windows 7 32-bit: wajib Python 3.8 32-bit.

set PY32=
for %%P in (
  "%LocalAppData%\Programs\Python\Python38-32\python.exe"
  "C:\Python38-32\python.exe"
  "C:\Python38\python.exe"
) do (
  if exist %%P set PY32=%%P
)

if "%PY32%"=="" (
  echo Python 3.8 32-bit tidak ditemukan.
  echo Install Python 3.8.10 ^(Windows x86^) dari python.org,
  echo lalu sesuaikan path di build.bat jika lokasinya berbeda.
  pause
  exit /b 1
)

echo Memakai: %PY32%
%PY32% --version
%PY32% -c "import struct; print('Arsitektur:', struct.calcsize('P')*8, 'bit')"

%PY32% -m pip install pypdf==4.3.1 pyinstaller==5.13.2
%PY32% -m PyInstaller --noconfirm --clean --windowed --onedir --name SplitSkripsi split_skripsi.py

echo.
echo Selesai: folder dist\SplitSkripsi ^(salin seluruh folder ke laptop^)
pause
