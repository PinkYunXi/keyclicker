@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

echo [1/4] 检查依赖...
python -c "import PyQt6, keyboard" 2>nul || (
    echo     正在安装依赖: PyQt6 keyboard
    python -m pip install -r requirements.txt || goto :fail
)
python -c "import PyInstaller" 2>nul || (
    echo     正在安装 PyInstaller
    python -m pip install pyinstaller || goto :fail
)

echo [2/4] 运行测试...
python -m unittest discover -s tests || goto :fail

echo [3/4] 打包单文件 exe...
python -m PyInstaller --noconfirm KeyClicker.spec || goto :fail

echo [4/4] 打包便携目录版...
python -m PyInstaller --noconfirm --workpath build-portable --distpath dist KeyClicker-portable.spec || goto :fail

echo.
echo 打包完成:
echo   单文件:     %~dp0dist\KeyClicker.exe
echo   便携目录版: %~dp0dist\KeyClicker\KeyClicker.exe
echo   （受限环境 / 单文件报临时目录错误时，优先用便携目录版）
goto :eof

:fail
echo.
echo 构建失败，请检查上方错误信息。
exit /b 1
