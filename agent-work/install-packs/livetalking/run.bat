@echo off
chcp 65001 >nul
cd /d %~dp0livetalking
echo ============================================
echo  LiveTalking source install - step 1 of 1
echo  This window must stay open. Downloads are
echo  several GB. Do not close it.
echo ============================================
where py >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Python launcher not found. Install Python 3.12 first.
  pause
  exit /b 1
)
if not exist .venv (
  echo Creating virtual environment...
  py -3.12 -m venv .venv
)
call .venv\Scripts\activate.bat
python ..\install-and-setup.py
echo.
echo Setup script finished. If you see SETUP DONE above,
echo double-click start.bat next. Otherwise screenshot
echo the red error lines and send them to Muse.
pause
