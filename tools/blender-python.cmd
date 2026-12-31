@echo off
if not defined BLENDER_EXE exit /b 2
"%BLENDER_EXE%" --background --factory-startup --disable-autoexec --python-exit-code 1 --python "%~dp0blender_python.py" -- %*
exit /b %errorlevel%
