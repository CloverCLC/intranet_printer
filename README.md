# 内网远程打印

在连接打印机的 Windows 电脑上运行本服务。同一内网中的手机或电脑打开网页，输入共享密码后上传文件，由这台电脑完成打印。

## 项目结构

```
intranet_printer/
  src/                   Python 源码
    app.py               Flask 入口：登录、上传、打印
    config.py            读取 config.json
    converter.py         TXT / 图片 / Office 转为可打印文件
    printer.py           枚举打印机，调用 SumatraPDF 静默打印
    validate.py          扩展名与文件头校验
    check_deps.py        启动前依赖检查
  scripts/               Windows 批处理
    start.bat            调用 start.py
    run.bat              与 start.bat 相同
    check.bat            仅检查依赖
    open_firewall.bat    放行打印端口（需管理员）
  templates/             登录页、上传页
  static/                页面样式与脚本
  start.py               一键创建 uv 环境、检查依赖并启动
  requirements.txt
  config.example.json    配置示例
```

运行后会自动生成 `config.json`、`.venv/`、`tmp/`。若把 SumatraPDF 便携版放到 `tools/SumatraPDF.exe`，服务会自动识别。这些本地文件不纳入 Git。

## 环境要求

打印主机需要：

- Windows 10/11
- Python 3.12（`pywin32` 当前版本需要 3.12 或 3.13，暂不支持 3.14）
- [uv](https://docs.astral.sh/uv/)
- 已安装并能本地打印的打印机驱动
- SumatraPDF（用于静默打印 PDF 和常见图片）
- 处理 Word / Excel 时，安装 LibreOffice，或本机已安装 Microsoft Word / Excel

支持格式：`.pdf` `.jpg` `.jpeg` `.png` `.bmp` `.gif` `.webp` `.txt` `.doc` `.docx` `.xls` `.xlsx`

安装 uv（任选一种）：

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

或：

```powershell
pip install uv
```

安装完成后重新打开终端，确认 `uv --version` 可用。

## 安装与启动

在项目根目录执行：

```powershell
uv run python start.py
```

首次运行会自动用 `uv venv` 创建 `.venv`，再用 `uv pip install -r requirements.txt` 安装依赖，并在 `config.json` 不存在时从示例复制一份。启动后请编辑 `config.json`：

- `password`：改成自己的共享密码
- `port`：默认 `8080`
- `sumatra_path`：SumatraPDF 完整路径。留空时会查找 `tools\SumatraPDF.exe` 和常见安装目录
- `libreoffice_path`：LibreOffice 的 `soffice.exe` 路径。留空则自动查找；找不到时改用 Word / Excel

安装 SumatraPDF：

1. 从 [SumatraPDF 官网](https://www.sumatrapdfreader.org/) 下载安装版或 64 位便携版
2. 便携版可放到 `tools\SumatraPDF.exe`

安装 LibreOffice（推荐，后台转换更稳）：

1. 从 [LibreOffice 官网](https://www.libreoffice.org/) 安装
2. 默认路径一般是 `C:\Program Files\LibreOffice\program\soffice.exe`

如果主机已经安装 Microsoft Office，也可以不装 LibreOffice。服务会调用 Word / Excel 把文档转成 PDF。

如需单独检查依赖，可运行 `scripts\check.bat`。Windows 也可双击 `scripts\start.bat` 或 `scripts\run.bat`，效果与 `uv run python start.py` 相同。

本机浏览器打开：

```
http://127.0.0.1:8080
```

先输入 `config.json` 中的共享密码，再上传文件打印。

## 内网访问

1. 服务默认监听 `0.0.0.0:8080`，允许局域网其他设备连接。
2. 在打印主机运行 `ipconfig`，找到当前 IPv4，例如 `192.168.1.23`。
3. 其他设备访问 `http://192.168.1.23:8080`。页面右侧也会显示检测到的地址。
4. 用管理员身份运行 `scripts\open_firewall.bat`，放行 TCP 8080。也可手动执行：

```powershell
netsh advfirewall firewall add rule name="Intranet Printer" dir=in action=allow protocol=TCP localport=8080 profile=private,domain
```

5. 确认同学设备和打印主机在同一网段。校园网里常见这些问题：
   - 访客 Wi-Fi 与办公网隔离，手机打不开页面
   - 无线 AP 开启客户端隔离，设备之间不能互访
   - 需要连同一个 VLAN，或使用未隔离的内网
6. 主机 IP 如果会变，可在路由器做 DHCP 保留。
7. 打印主机需保持开机、不休眠，打印机保持就绪。
8. 这是内网服务，不要把 8080 映射到公网。

启动后建议在真正连接打印机的电脑上自检：本机 `http://127.0.0.1:8080` 能登录；另一台同网设备用主机 IP 能打开页面并提交打印。没有打印机的开发电脑只需确认服务能启动、页面能打开。

## 打印路径

1. 校验登录、扩展名、文件头和大小。
2. 文件保存到临时目录。
3. PDF 和常见图片交给 SumatraPDF；WEBP、TXT 先转 PDF；Office 文档用 LibreOffice 或 Word / Excel 转 PDF。
4. SumatraPDF 静默把文件送到指定打印机，进入 Windows 打印队列。
5. 提交成功后等待打印队列处理完该文档，再删除本次临时文件；转换失败则立即清理。

打印机列表通过 Windows 打印 API（pywin32）读取。请用安装了打印机的同一个 Windows 用户运行服务。

## 可选：注册为后台服务

如果希望开机后自动提供打印，可用 [NSSM](https://nssm.cc/) 把服务挂到当前用户下，不要用 Local System，否则可能看不到该用户安装的打印机。

示例（路径按实际安装位置修改）：

```powershell
nssm install IntranetPrinter "C:\Users\当前用户\.local\bin\uv.exe" "run python src\app.py"
nssm set IntranetPrinter AppDirectory "E:\gitlab\intranet_printer"
nssm set IntranetPrinter ObjectName ".\当前Windows用户名" "Windows登录密码"
nssm start IntranetPrinter
```

服务方式运行前，先确认 `src\check_deps.py` 已通过，并且 `config.json` 密码已修改。

## 常见问题

- 提示未找到 uv：先安装 uv，并重新打开终端。
- 页面提示未找到 SumatraPDF：安装后重启服务，或把路径写入 `config.json`。
- Word 文件转换失败：确认 Word 能手动打开该文件，且服务不是在无桌面权限的系统账户下运行。
- 其他设备无法打开页面：检查是否同一网段、防火墙是否放行、服务是否监听 `0.0.0.0`。
- 任务已提交但不出纸：到 Windows“打印机和扫描仪”里查看队列是否暂停、缺纸或离线。
