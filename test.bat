@echo off
"%SystemRoot%\System32\chcp.com" 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo 请先双击 run.bat 或 build.bat 准备好环境
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -m unittest tests.test_core tests.test_gui_logic tests.test_gomoku tests.test_duck tests.test_spy tests.test_liar tests.test_stream tests.test_v30 tests.test_farm tests.test_farm3d tests.test_farm44 tests.test_v441 tests.test_v444 tests.test_v446 tests.test_v450 tests.test_v451 tests.test_v452 tests.test_v453 tests.test_v454 tests.test_v456 tests.test_v463 tests.test_v464 tests.test_v465 tests.test_v470 tests.test_v471 tests.test_v472 tests.test_v473 tests.test_v474 tests.test_v480 tests.test_arcade_common tests.test_merge30 tests.test_cloud30 -v
pause
