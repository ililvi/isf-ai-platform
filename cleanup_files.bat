
@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" -c "from app import app; from services.file_cleanup import cleanup_expired_files; ctx=app.app_context(); ctx.push(); cleanup_expired_files(); ctx.pop()" >> "cleanup_files.log" 2>&1
