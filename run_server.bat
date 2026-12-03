@echo off
setlocal
cd /d "%~dp0"

echo Applying database migrations...
python manage.py migrate --noinput
if errorlevel 1 goto :error

echo.
echo CertChain is starting at http://127.0.0.1:8000/
echo Press Ctrl+C to stop the server.
python manage.py runserver 127.0.0.1:8000 --noreload
exit /b %errorlevel%

:error
echo.
echo CertChain could not start. Run setup_demo.bat first.
exit /b 1
