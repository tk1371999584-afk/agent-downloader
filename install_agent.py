# -*- coding: utf-8 -*-
r"""
AI Agent 下载器 · 安装脚本
用法：
  python install_agent.py           # 交互（双击 .bat 走这里，装完按回车关闭）
  python install_agent.py --yes     # 无人值守（一行安装命令走这里，不等待输入）
  python install_agent.py --no-mcp  # 不检查/安装 mcp 库（只配命令行 dl）

它会：① 找本机 Python；②（可选）确保 mcp 库在；③ 生成 mcp_config.json（路径全自动）；
④ 真下一个小文件冒烟测；⑤ 打印怎么接进各种 AI。
"""
import os
import sys
import json
import shutil
import argparse
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
DLMCP = os.path.join(HERE, "dlmcp.py")


def check_mcp():
    try:
        import mcp  # noqa: F401
        return True
    except Exception:
        return False


def ensure_mcp(auto_install=True):
    if check_mcp():
        return True
    if not auto_install:
        return False
    print("· 正在安装 mcp 依赖（pip install mcp）...")
    for extra in ([], ["--user"]):
        try:
            r = subprocess.run([PY, "-m", "pip", "install", "mcp"] + extra,
                               capture_output=not sys.stdout.isatty())
            if check_mcp():
                print("· mcp 安装完成")
                return True
        except Exception:
            pass
    return check_mcp()


def smoke_test(quiet=False):
    if not quiet:
        print("· 测试下载核心（下一个几 KB 小文件）...")
    try:
        sys.path.insert(0, HERE)
        import dlmcp
        r = dlmcp.download(
            "https://registry.npmmirror.com/-/binary/node/v20.11.1/SHASUMS256.txt",
            dir=os.path.join(HERE, "_smoketest"), use_proxy=False)
        ok = r.startswith("✔")
        if not quiet:
            print("   " + r.replace("\n", " "))
        shutil.rmtree(os.path.join(HERE, "_smoketest"), ignore_errors=True)
        return ok
    except Exception as e:  # noqa: BLE001
        if not quiet:
            print("   测试失败:", e)
        return False


def gen_config():
    cfg = {"mcpServers": {"dl-download": {"command": PY, "args": [DLMCP]}}}
    out = os.path.join(HERE, "mcp_config.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    return out, cfg


HELP = r"""
============================================================
   怎么把它加到你的 AI agent（三选一，看你用什么）
============================================================
【A. Claude Code / Claude Desktop / Cursor / Codex 等】
  把 {CFG} 里 "dl-download" 那一段，
  合并进你的 MCP 配置（claude_desktop_config.json 或项目 .mcp.json），重启程序。
  → 之后对 AI 说「帮我下载 <链接>」，它就会调用 download 工具。

【B. 用 Orca（跟分享给你那人一样的 bot）】
  终端里粘这行：
  orca bot tools add "{PY}" "{DLMCP}" --name dl-download

【C. 只要命令行、不接 agent】
  "{PY}" "{HERE}\dl.py" <下载链接>
  或把这个目录加进 PATH，直接敲 dl <链接>（本目录已带 dl.cmd）。
------------------------------------------------------------
下载默认存系统「下载」文件夹；想换目录在调用时指定。
没装 Clash 代理也能用：自动直连 + GitHub 多镜像加速，不报错。
============================================================
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--yes", action="store_true", help="无人值守，不等待输入")
    ap.add_argument("--no-mcp", action="store_true", help="不检查/安装 mcp 库")
    args = ap.parse_args()
    interactive = (not args.yes) and sys.stdin.isatty()

    print("=" * 60)
    print("  AI Agent 下载器 · 安装")
    print("=" * 60)
    print("Python:", PY)
    print("目录  :", HERE)

    if not args.no_mcp:
        if not ensure_mcp(auto_install=True):
            print("\n[!] 无法自动安装 mcp 库。请手动运行：")
            print('    "%s" -m pip install mcp' % PY)
            print("（仅用命令行 dl 的话，可以加 --no-mcp 重新运行，不需要 mcp。）")
            if interactive:
                input("\n按回车关闭...")
            return 1

    cfg_path, cfg = gen_config()
    print("\n· 已生成 MCP 配置：", cfg_path)
    print("  " + json.dumps(cfg, ensure_ascii=False))

    ok = smoke_test(quiet=not interactive)
    print("\n" + HELP.format(CFG=cfg_path, PY=PY, DLMCP=DLMCP, HERE=HERE))
    if ok:
        print("✔ 下载核心测试通过，可以用了。")
    else:
        print("⚠ 下载核心自测没成功（多为网络/防火墙），功能本身应无问题，可先接进 AI 试试。")

    if interactive:
        input("\n按回车关闭...")


if __name__ == "__main__":
    sys.exit(main() or 0)
