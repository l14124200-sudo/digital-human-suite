@echo off
chcp 65001 >nul
cd /d %~dp0livetalking
call .venv\Scripts\activate.bat
echo Starting LiveTalking (musetalk) on port 8010 ...
echo Open http://localhost:8010 in Edge after it starts.
python app.py --model musetalk --avatar_id musetalk_avatar1 --listenport 8010
pause
