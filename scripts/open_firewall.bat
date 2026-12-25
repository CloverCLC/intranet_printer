@echo off
net session >nul 2>&1
if errorlevel 1 (
  echo 请右键“以管理员身份运行”此脚本。
  pause
  exit /b 1
)
netsh advfirewall firewall delete rule name="Intranet Printer" >nul 2>&1
netsh advfirewall firewall add rule name="Intranet Printer" dir=in action=allow protocol=TCP localport=8080 profile=private,domain
echo 已放行 TCP 8080。若修改了 config.json 中的端口，请同步改这条规则。
pause
