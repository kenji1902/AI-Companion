@echo off
echo Killing processes on ports 3000, 4000, 5000, 5010...
echo.

for %%p in (3000 4000 5000 5010) do (
  for /f "tokens=5" %%a in ('netstat -ano ^| findstr /R "LISTENING" ^| findstr ":%%p "') do (
    taskkill /F /PID %%a 2>nul && echo Killed PID %%a on port %%p
  )
)

echo Done.
