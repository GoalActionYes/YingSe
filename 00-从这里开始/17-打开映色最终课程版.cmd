@echo off
chcp 65001 >nul
call "%~dp015-打开映色课程版.cmd" --course-final %*
exit /b %ERRORLEVEL%
