@echo off
REM 检查文件编码：确保以 ANSI 或 GBK 保存。

set FRONTEND_DIR=client
set ENV_NAME=fatigue

echo ==================================================
echo      开始启动课堂人脸疲劳检测系统...
echo      (脚本位于项目根目录)
echo ==================================================
echo.

REM --- 检查 Conda 环境是否存在 ---
echo 正在检查 Conda 环境 '%ENV_NAME%' 是否存在...
REM 使用 findstr 精确查找环境名称开头的行
conda info --envs | findstr /B /C:"%ENV_NAME% " > nul
if errorlevel 1 (
    echo *** 严重错误: Conda 环境 '%ENV_NAME%' 未找到。请先创建环境。 ***
    echo.
    echo 可用环境列表:
    conda info --envs
    echo.
    echo 按任意键退出...
    pause > nul
    goto :eof
) else (
    echo Conda 环境 '%ENV_NAME%' 已找到。
)
echo.

REM --- 启动后端 Flask 服务 (使用 conda run) ---
echo 准备启动后端服务 (将在 '%ENV_NAME%' 环境中运行 python run.py)...
echo   - 目标目录: %cd%
REM 使用 conda run 在指定环境中执行命令，避免显式 activate
START "Backend Server (Flask)" cmd /k "echo 正在 '%ENV_NAME%' 环境中启动后端... & conda run -n %ENV_NAME% --no-capture-output --live-stream python run.py & echo. & echo 后端服务已尝试启动，请查看此窗口日志。按 Ctrl+C 停止服务。 & pause"
echo 后端服务启动命令已在新窗口发出... (请关注新窗口)
echo.
REM --no-capture-output --live-stream 确保实时看到 Python 输出

REM --- 启动前端 React 服务 (假设 npm 在基础环境或系统路径中) ---
echo 准备启动前端开发服务器 (npm start)...
REM 切换到前端子目录
cd /d "%FRONTEND_DIR%"
if errorlevel 1 (
    echo *** 严重错误: 无法切换到前端目录 '%cd%\%FRONTEND_DIR%'。请检查 'client' 目录是否存在。 ***
    cd ..
    echo.
    echo 按任意键退出...
    pause > nul
    goto :eof
)
echo   - 目标目录: %cd%
REM 前端通常不需要特定的 Conda 环境，直接运行 npm start
START "Frontend Server (React)" cmd /k "echo 正在启动前端开发服务器... & npm start & echo. & echo 前端服务已尝试启动，请查看此窗口日志和浏览器。按 Ctrl+C 停止服务。 & pause"
echo 前端服务启动命令已在新窗口发出... (请关注新窗口)
echo.
REM 切换回项目根目录
cd ..

echo ==================================================
echo      所有启动命令已发出。
echo      请检查新打开的两个窗口。
echo.
echo      通常访问地址:
echo        前端: http://localhost:3000 (或其他 npm start 指定的端口)
echo        后端 API: http://localhost:5001
echo ==================================================
echo.

REM 脚本主体执行完毕
goto :eof

:eof
echo 脚本执行结束。