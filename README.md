# Agent Downloader · 给 AI Agent 用的高速下载器

把「多连接分段 + GitHub 多镜像加速 + 自动选最快节点」打包成一个 **MCP 工具**（名字 `download`），
让你的 AI 直接帮你下文件——你只要说一句「帮我下这个 <链接>」，不用开界面、不用敲命令。

- 底层引擎：**aria2**（业界最强下载器内核，本仓库已内置 Windows 版 `aria2/aria2c.exe`，免安装）
- 实测：GitHub 116MB 文件约 19 秒、峰值 25MB/s；国内镜像 28MB 约 2 秒
- 纯本地，不上传任何东西

---

## 一条命令安装（Windows）

打开 **PowerShell**（开始菜单搜 `PowerShell`），粘贴运行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://raw.githubusercontent.com/tk1371999584-afk/agent-downloader/main/install.ps1 | iex"
```

它会自动：下载本仓库 → 装到 `%LOCALAPPDATA%\AgentDownloader` → 找到你的 Python →
生成 MCP 配置 → 真下一个文件测通 → 把 `dl` 命令加进 PATH。

> 前提：电脑已装 **Python 3.9+**（[下载](https://www.python.org/downloads/)，装时勾 **Add Python to PATH**）。
> 装完新开一个终端，`dl` 命令才生效。

---

## 装完怎么用

### 方式 A：接进你的 AI（推荐，最省事）

安装脚本会生成 `%LOCALAPPDATA%\AgentDownloader\mcp_config.json`，把它里面 `"dl-download"` 那一段
合并进你的 MCP 配置即可（Claude Desktop 是 `claude_desktop_config.json`，Cursor/项目常用 `.mcp.json`），重启程序。
之后你对 AI 说「帮我下载 https://xxx/yyy.zip」，它就调用 `download` 工具。

**如果用 Orca（跟分享给你的人一样的 bot）**，终端里直接粘这一行（路径按安装时打印的为准）：

```
orca bot tools add "%LOCALAPPDATA%\AgentDownloader\python路径" "%LOCALAPPDATA%\AgentDownloader\dlmcp.py" --name dl-download
```

### 方式 B：只想命令行

新开终端，直接：

```
dl <下载链接>
```

常用参数：`--dir 目录` 换保存位置、`--conns 16` 连接数、`--no-proxy` 直连、`--no-mirror` 关 GitHub 多镜像。
多个链接串行下：`dl a.zip b.zip c.zip`。

---

## 说明

- **存哪**：默认系统「下载」文件夹；想换加 `--dir`，或让 AI 下的时候说一声。
- **没装 Clash 代理也能用**：自动直连 + GitHub 多镜像照常加速，不报错。
- **连 GitHub 慢**：本版内置 3 个加速镜像，一般够用；特别慢可加大 `--conns`。
- **可选**：装了 `pywin32` 才能自动切换 Clash 节点选最快；没装就跳过，不影响下载。

---

## 目录结构

```
dl.py / dl.cmd     命令行版
dlmcp.py           MCP 工具（供 AI 调用）
dlcore.py          下载核心
engine.py          aria2 引擎 + Clash 节点控制
install_agent.py   安装脚本
install.ps1        一键安装（PowerShell 跑的那个）
aria2/aria2c.exe   内置下载引擎（免安装）
```

## License

MIT
