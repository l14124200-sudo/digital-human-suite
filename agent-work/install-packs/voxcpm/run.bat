@echo off
cd /d %~dp0
echo [1/4] creating venv...
py -3.12 -m venv .venv
call .venv\Scripts\activate.bat
echo [2/4] upgrading pip...
python -m pip install -U pip -i https://pypi.tuna.tsinghua.edu.cn/simple
echo [3/4] installing voxcpm (torch is big, several GB, be patient)...
pip install voxcpm modelscope soundfile -i https://pypi.tuna.tsinghua.edu.cn/simple
echo [4/4] downloading model and generating voice samples...
python install-and-test.py
echo.
echo Finished. The samples folder is next to this file.
pause
