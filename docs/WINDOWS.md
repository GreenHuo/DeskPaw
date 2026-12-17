# DeskPaw Windows 版

## 使用

目标环境：Windows 10 / 11，x64。双击 `DeskPaw-Setup-x64.exe` 安装，完成后可从开始菜单运行，并能在 Windows“已安装的应用”中卸载。也可直接运行免安装的 `DeskPaw.exe`。两种方式都不需要安装 Python。

托盘爪印和宠物右键菜单都能打开宠物管理。支持任意位置拖放、窗口上沿自动吸附、全桌面小游戏、聊天和宠物性格设定。

设置、心情和位置保存在 `%APPDATA%\DeskPaw`，与程序文件分开；API Key 保存在当前用户的 Windows 凭据管理器，设置文件不包含密钥。自定义姓名、性格、背景和提示词会随聊天请求发送给选择的 AI 服务。

## 手动覆盖安装

1. 等聊天回复完成，右键桌宠或任务栏托盘里的爪印，选择“退出”。仅关闭管理台或隐藏桌宠会让小八继续在后台运行。
2. 等几秒，双击新版安装包，选择原安装目录。无需卸载旧版，养成数据和设置会保留。
3. 如果旧安装器显示 `MoveFile failed; code 5`，退出桌宠后选 **Try again**。请勿选择 **Skip this file**，否则可能保留旧版程序。仍然失败时，取消安装，重启电脑，在启动小八之前运行新安装包。

从 0.3.1 开始，手动覆盖和应用内更新都会在复制前检查安装目录和已有的 `DeskPaw.exe`。遇到持续占用，手动安装会提示退出后重试，静默安装最多等待约 30 秒，超时会停止替换。若已确认小八退出，请检查文件是否只读、当前账户能否修改这个目录，以及安全软件是否拦截了操作。

安装程序不再请求 Windows 关闭其他应用。手动安装完成时默认不启动桌宠，确认桌面正常后可从开始菜单启动。应用内明确选择“重启并更新”仍会重新打开小八。

如果屏幕变黑，请先停止重复安装。若光标还在、桌面和任务栏消失，按 `Ctrl + Shift + Esc` 打开任务管理器，右键“Windows 资源管理器”选择“重新启动”。如果没有该进程，选择“运行新任务”，输入 `explorer.exe` 后按回车。参见[微软黑屏排查说明](https://support.microsoft.com/zh-cn/windows/hardware/display-graphics/troubleshooting-blank-screens-in-windows)。

排查时请区分安装过程中、点击完成后和启动桌宠后三个时点。安装日志保存在当前账户的 `%TEMP%` 中，文件名类似 `Setup Log 2026-12-17 #001.txt`。需要反馈时只摘取有关错误或 `DeskPaw: waiting` 的几行，隐去用户名和个人路径。

## 收到新版提醒后

从 0.3.0 开始，安装版和免安装版启动约 15 秒后会向 [DeskPaw 的 GitHub Releases](https://github.com/GreenHuo/DeskPaw/releases) 查询正式版，持续运行期间每 24 小时检查一次。后台检查不会上传聊天、设置或密钥。可在设置底部关闭“自动检查更新”，也可随时右键小八或托盘爪印，选择“检查更新…”。

1. 发现新版后，在通知或右键菜单里打开更新窗口，查看版本、更新说明和下载大小。
2. 点击“下载更新”。下载时可以取消或让窗口在后台运行。客户端会核对安装包地址、大小和 GitHub 提供的 SHA-256 摘要。校验失败不会启动安装程序。
3. 下载完成后，处理未发送的消息，等待当前回复完成并结束小游戏。点击“重启并更新”才会退出小八、在原目录更新并重新打开程序。安装器不会重启电脑。

免安装版使用相同的更新包，仅替换原目录中的 `DeskPaw.exe`，不增加开始菜单项或卸载项。请保留这个文件名并放在当前用户可写的文件夹里。更新后养成数据和设置仍在，当前聊天会话会结束。安装包未做代码签名，校验依赖仓库及 GitHub 提供的发布信息。

**从旧版首次升级**：旧版没有检查更新的功能。退出旧版，手动运行一次新版安装程序。使用免安装版时，退出后解压新版压缩包，用其中的 `DeskPaw.exe` 替换旧文件即可。

## 在 Windows 本地打包

1. 安装 Python 3.12 x64，安装时启用 Python Launcher；另需安装 [Inno Setup 6 或 7](https://jrsoftware.org/isinfo.php)。
2. 在项目目录打开 PowerShell，执行：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\build-windows.ps1
```

脚本会创建 `.venv-win`、安装依赖、运行测试、生成单文件程序并检查启动，然后编译安装程序，在临时目录中实际安装、检查启动并卸载。启动检查还会让打包程序启动内置 Excel MCP 子进程，验证工具发现和中文表格读取，检查无控制台模式下的通信。

产物：

- `dist\DeskPaw-Setup-x64.exe`：当前用户安装程序，提供开始菜单入口、可选桌面快捷方式和卸载功能。
- `dist\DeskPaw.exe`：免安装的 Windows 可执行程序。
- `dist\DeskPaw-Windows-x64.zip`：程序与本说明。
- `dist\windows-self-test.json`：打包程序的启动检查报告。
- `dist\windows-installer-self-test.json`：安装后程序的启动检查报告。

应用图标、透明素材、Qt 运行库和窗口插件都包含在程序内。安装程序默认放在当前用户的 `%LOCALAPPDATA%\Programs\DeskPaw`，不要求管理员权限。配置与密钥分别留在 `%APPDATA%\DeskPaw` 和 Windows 凭据管理器，卸载时不会清除这些用户数据。安装程序目前未做代码签名，Windows 可能提示来源未知。

## 使用 GitHub Actions

项目包含 `.github/workflows/windows.yml`。推送到 `build/windows-*` 或 `codex/windows-*` 分支会自动构建；工作流进入主分支后，也可在仓库 Actions 页面选择 **Windows application → Run workflow**。完成后分别下载 **DeskPaw-Installer-x64** 安装程序或 **DeskPaw-Portable-x64** 免安装版；**DeskPaw-Windows-verification** 包含启动检查报告。工作流会在 Windows 2022 x64 环境中执行同一个打包脚本。

## 发布可供自动检查的版本

构建分支只提供测试包。准备正式发布时，在 `deskpaw/__init__.py` 与 `packaging/windows-version.txt` 同步递增版本号，例如 `0.3.1` 和 `0.3.1.0`，然后在经过验证的提交上创建同名的带注释标签 `v0.3.1`。将面向用户的更新公告写入标签注释。向 GreenHuo/DeskPaw 推送该标签将触发正式发布，工作流校验版本、运行测试、验证安装版与免安装版原地更新后，把两个文件发布到 GitHub Releases。不会覆盖同名发布。

客户端只接收版本号严格高于本地版本的 `v主版本.次版本.修订号` 正式版。草稿、预发布和普通分支的 Actions 工件不会触发更新。版本发现和文件校验依据 [GitHub Releases API](https://docs.github.com/en/rest/releases/releases#get-the-latest-release)。

## 构建与验证边界

PyInstaller 的 Windows 程序需要在 Windows 环境构建，不能把 macOS 的产物改成 `.exe`。[PyInstaller 官方说明](https://pyinstaller.org/en/stable/usage.html)。安装程序由 [Inno Setup](https://jrsoftware.org/isinfo.php) 在同一 Windows 环境编译。

Windows 原生适配使用 [EnumWindows](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-enumwindows) 与 [DWM 窗口边界](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getwindowrect)，并换算为 Qt 的显示器坐标；密钥使用 [Windows Credential Manager](https://learn.microsoft.com/en-us/windows/win32/api/wincred/nf-wincred-credwritew)。

在 Windows 构建通过且打包程序启动检查成功前，不能把本机 macOS 的测试结果视为 Windows 原生运行验证。
