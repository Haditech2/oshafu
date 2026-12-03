@echo off
setlocal
cd /d "%~dp0"

echo [1/3] Installing dependencies...
python -m pip install -r requirements.txt
if errorlevel 1 goto :error

echo [2/3] Applying database migrations...
python manage.py migrate --noinput
if errorlevel 1 goto :error

echo [3/3] Creating demo users and certificate...
python manage.py seed_demo
if errorlevel 1 goto :error

echo.
echo Setup complete. Run run_server.bat to start CertChain.
exit /b 0

:error
echo.
echo Setup failed. Review the error above.
exit /b 1
