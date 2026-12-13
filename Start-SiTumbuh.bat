@echo off
setlocal EnableExtensions
chcp 65001 >nul

REM Letakkan file ini di root folder SiTumbuh-clone (sejajar dengan artisan).
set "ROOT=%~dp0"
set "IOTDIR=%ROOT%yolo"
set "PYTHON=%IOTDIR%\.venv\Scripts\python.exe"
set "IOT_SCRIPT=%IOTDIR%\situmbuh_yolo_stunting.py"
set "PHP_EXE=D:\xampp\php\php.exe"

if not exist "%ROOT%artisan" (
  echo [ERROR] artisan tidak ditemukan. Salin file BAT ini ke root project SiTumbuh-clone.
  pause
  exit /b 1
)
if not exist "%PYTHON%" (
  echo [ERROR] Python virtual environment tidak ditemukan: %PYTHON%
  echo Pastikan folder yolo\.venv sudah dibuat dan library IoT sudah terpasang.
  pause
  exit /b 1
)
if not exist "%IOT_SCRIPT%" (
  echo [ERROR] Program IoT tidak ditemukan: %IOT_SCRIPT%
  pause
  exit /b 1
)
if not exist "%PHP_EXE%" set "PHP_EXE=php"
where "%PHP_EXE%" >nul 2>&1
if errorlevel 1 if not exist "%PHP_EXE%" (
  echo [ERROR] PHP tidak ditemukan. Periksa instalasi XAMPP/PATH.
  pause
  exit /b 1
)

if not exist "%ROOT%vendor\autoload.php" (
  echo [ERROR] Dependensi Laravel belum siap. Jalankan composer install dari root project.
  pause
  exit /b 1
)
if not exist "%ROOT%node_modules" (
  echo [WARNING] node_modules belum ada. Jika Vite dibutuhkan, jalankan npm install terlebih dahulu.
)

echo.
echo =====================================================
echo  SiTumbuh - memulai layanan lokal dari satu klik
echo =====================================================
echo Root: %ROOT%
echo Pastikan port 8000 dan 8080 belum dipakai layanan lain.
echo.

REM Python tetap menjadi backend hardware, tetapi otomatis dimulai oleh launcher.
start "SiTumbuh - IoT Backend" /D "%IOTDIR%" powershell.exe -NoExit -ExecutionPolicy Bypass -Command "Set-Location -LiteralPath '%IOTDIR%'; & '%PYTHON%' '%IOT_SCRIPT%'"
start "SiTumbuh - Laravel" /D "%ROOT%" powershell.exe -NoExit -ExecutionPolicy Bypass -Command "Set-Location -LiteralPath '%ROOT%'; & '%PHP_EXE%' artisan serve"
if exist "%ROOT%package.json" if exist "%ROOT%node_modules" (
  start "SiTumbuh - Vite" /D "%ROOT%" powershell.exe -NoExit -ExecutionPolicy Bypass -Command "Set-Location -LiteralPath '%ROOT%'; npm run dev"
)

echo Menunggu layanan lokal menyala. Browser akan dibuka sebentar lagi.
timeout /t 7 /nobreak >nul
start "" "http://127.0.0.1:8000"
echo.
echo Jendela IoT dan Laravel tetap berjalan di belakang layar.
echo Tutup aplikasi dengan Ctrl+C pada jendela proses terkait.
endlocal
