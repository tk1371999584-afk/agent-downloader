# -*- coding: utf-8 -*-
"""
dl 的 MCP 服务：给 AI agent 提供 download 工具。
底层复用同目录 dlcore.Downloader（aria2 引擎 + GitHub 多镜像 + 智能选节点）。

单独运行（供 MCP 客户端通过 stdio 拉起）：
    python dlmcp.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import dlcore  # noqa: E402

from mcp.server.fastmcp import FastMCP  # noqa: E402


def _default_dir():
    """默认下载目录：本机（有 D:\\EDGE下载文件夹）就用它；换到别人机器自动落到系统「下载」夹。"""
    tk_dir = r"D:\EDGE下载文件夹"
    if os.path.isdir(tk_dir):
        return tk_dir
    home = os.path.expanduser("~")
    for cand in (os.path.join(home, "Downloads"), os.path.join(home, "下载")):
        if os.path.isdir(cand):
            return cand
    return os.path.join(home, "Downloads")


DEFAULT_DIR = _default_dir()

mcp = FastMCP("dl")


@mcp.tool()
def download(url: str, dir: str = DEFAULT_DIR, conns: int = 16,
             use_proxy: bool = True, mirror: bool = True,
             out_name: str = "") -> str:
    """用多连接分段 + aria2 引擎下载一个文件，自动选最快的 Clash 节点、GitHub 自动多镜像加速。

    参数：
      url       下载链接（http/https 直链；GitHub release 链接会自动走多镜像）
      dir       保存目录，默认系统「下载」文件夹（本机为 D:\\EDGE下载文件夹）
      conns     每个文件的并发连接数，默认 16
      use_proxy 是否走本地 Clash 代理（默认 True；国内直链可设 False）
      mirror    是否对 GitHub 链接启用多镜像加速（默认 True）
      out_name  指定保存文件名（留空则用服务器给的名字）
    返回：一行结果摘要（成功 = 路径 / 大小 / 用时 / 平均速度；失败 = 错误原因）
    超时：大文件可能下载几分钟，工具会阻塞到下载完成再返回。
    """
    d = dlcore.Downloader(conns=int(conns), use_proxy=bool(use_proxy),
                          mirror=bool(mirror), verbose=False)
    try:
        r = d.download(url, dir)
    except Exception as e:  # noqa: BLE001
        return "✘ 下载异常：%s" % e
    finally:
        d.close()

    if not r.get("ok"):
        return "✘ 下载失败：%s" % r.get("error")

    path = r["path"]
    if out_name:
        try:
            target = os.path.join(dir, out_name)
            if os.path.abspath(path) != os.path.abspath(target):
                if os.path.exists(target):
                    os.remove(target)
                os.replace(path, target)
                path = target
        except Exception as e:  # noqa: BLE001
            return "⚠ 下载成功但改名失败(%s)：%s" % (e, path)

    return "✔ 已下载：%s\n大小 %s ｜ 用时 %s ｜ 平均 %s/s" % (
        path, dlcore.fmt_size(r["size"]), dlcore.fmt_dur(r["dur"]),
        dlcore.fmt_size(r["avg"]))


if __name__ == "__main__":
    mcp.run()
