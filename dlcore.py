# -*- coding: utf-8 -*-
"""
下载核心（无界面）。给命令行 dl 与 MCP 工具共用。
封装 engine.py：aria2 多连接分段 + GitHub 多镜像 + Clash 自动选最快节点。
自动降级：没装 Clash / 代理不通 → 直连 + 仅 GitHub 多镜像，不报错。
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import engine


# ---------------------------------------------------------------- 工具
def fmt_size(n):
    n = float(n or 0)
    for u in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or u == "TB":
            return ("%.1f %s" % (n, u)) if u != "B" else ("%d %s" % (n, u))
        n /= 1024.0


def fmt_dur(sec):
    sec = int(round(sec or 0))
    if sec < 60:
        return "%d 秒" % sec
    if sec < 3600:
        return "%d 分 %d 秒" % (sec // 60, sec % 60)
    return "%d 时 %d 分 %d 秒" % (sec // 3600, (sec % 3600) // 60, sec % 60)


def _probe_proxy(proxy, timeout=1.5):
    """快速探测代理端口是否在监听。"""
    if not proxy:
        return False
    try:
        import socket
        hp = proxy.split("://", 1)[-1]
        host, _, port = hp.rpartition(":")
        s = socket.create_connection((host, int(port)), timeout=timeout)
        s.close()
        return True
    except Exception:
        return False


# ---------------------------------------------------------------- 主流程
class Downloader:
    """一次进程内复用同一个 aria2 引擎，可顺序下多个文件。"""

    def __init__(self, conns=16, use_proxy=True, mirror=True, verbose=False):
        self.conns = max(1, int(conns))
        self.use_proxy = use_proxy
        self.mirror = mirror
        self.verbose = verbose
        self.e = None
        self.kld = None          # Mihomo（可能不可用）
        self.node_ready = False
        self.current_node = ""

    def _log(self, msg):
        if self.verbose:
            print(msg, flush=True)

    def _ensure(self):
        if self.e is None:
            self.e = engine.Aria2Engine()
            self.e.start()
        if self.kld is None:
            try:
                m = engine.Mihomo()
                self.node_ready = m.available()
                if self.node_ready:
                    self.current_node = m.current_node()
            except Exception:
                self.node_ready = False
                m = None
            self.kld = m
        return self.e

    def _proxy(self):
        if not self.use_proxy:
            return None
        if _probe_proxy(engine.DEFAULT_PROXY):
            return engine.DEFAULT_PROXY
        return None

    def _choose_best_node(self, test_url):
        """延迟筛前 5 → 逐个 set_node 测速 2.5s → 选最快 → 留在最快节点。"""
        if not (self.node_ready and self.kld):
            return None
        try:
            delays = self.kld.group_delays()
        except Exception:
            return None
        best = (None, 0.0)
        for node, _ in delays[:5]:
            try:
                self.kld.set_node(node)
            except Exception:
                continue
            sp = engine.speed_test(engine.DEFAULT_PROXY, seconds=2.5, url=test_url) or 0.0
            self._log("  测速 %-18s %s" % (node, (fmt_size(sp * 1024) + "/s") if sp > 5 else "失败"))
            if sp > best[1]:
                best = (node, sp)
        if best[0]:
            try:
                self.kld.set_node(best[0])
            except Exception:
                pass
            self.current_node = best[0]
            self._log("  → 最快节点：%s（%s/s）" % (best[0], fmt_size(best[1] * 1024)))
            return best[0]
        return None

    def download(self, url, out_dir, on_progress=None):
        """下载单个 URL。返回 dict：ok/url/path/size/dur/avg/error。"""
        e = self._ensure()
        proxy = self._proxy()
        if not proxy and self.use_proxy:
            self._log("  代理端口不通，本次走直连")
        os.makedirs(out_dir, exist_ok=True)

        uris = [url]
        if self.mirror and engine.is_github(url):
            uris = [url] + engine.github_mirrors(url)
            self._log("  启用多镜像：官方 + %d 个加速源同时拉取" % (len(uris) - 1))

        if self.node_ready and engine.is_github(url):
            self._choose_best_node(url)

        name = engine.guess_name(url)
        t0 = time.time()
        res = {"ok": False, "url": url, "path": os.path.join(out_dir, name),
               "size": 0, "dur": 0.0, "avg": 0.0, "error": None}
        try:
            gid = e.add_uri(uris, out_dir, name, conns=self.conns, proxy=proxy)
        except Exception as ex:
            res["error"] = str(ex)
            return res

        stall = 0; switches = 0; last_done = 0
        while True:
            try:
                st = e.tell(gid)
            except Exception as ex:
                res["error"] = "查询进度失败：%s" % ex
                break
            status = st.get("status")
            done = int(st.get("completedLength", 0))
            total = int(st.get("totalLength", 0))
            speed = int(st.get("downloadSpeed", 0))
            if on_progress:
                try:
                    on_progress(done, total, speed, name)
                except Exception:
                    pass
            if status == "complete":
                res["ok"] = True
                res["size"] = total if total else done
                break
            if status in ("error", "removed"):
                res["error"] = st.get("errorMessage") or ("下载中断：%s" % status)
                break
            if total and done == last_done and speed == 0:
                stall += 1
            else:
                stall = 0
            last_done = done
            if stall >= 12 and switches < 3 and self.node_ready:
                stall = 0; switches += 1
                self._log("  速度掉到 0，换更快节点（第 %d/3 次）…" % switches)
                try:
                    delays = self.kld.group_delays()
                    cand = [n for n, _ in delays[:8] if n != self.current_node]
                    if cand:
                        self.kld.set_node(cand[0]); self.current_node = cand[0]
                except Exception:
                    pass
            time.sleep(0.5)

        res["dur"] = time.time() - t0
        if res["ok"] and res["dur"] > 0:
            res["avg"] = res["size"] / res["dur"]
        return res

    def close(self):
        if self.e:
            try:
                self.e.stop()
            except Exception:
                pass
            self.e = None


def _default_dir():
    """默认下载目录：有 D:\\EDGE下载文件夹 就用，否则落到系统「下载」文件夹。"""
    tk_dir = r"D:\EDGE下载文件夹"
    if os.path.isdir(tk_dir):
        return tk_dir
    home = os.path.expanduser("~")
    for cand in (os.path.join(home, "Downloads"), os.path.join(home, "下载")):
        if os.path.isdir(cand):
            return cand
    return os.path.join(home, "Downloads")


def download_many(urls, out_dir=None, conns=16,
                  use_proxy=True, mirror=True, verbose=False, on_progress=None):
    """下载多个 URL（串行）。返回结果列表。"""
    if out_dir is None:
        out_dir = _default_dir()
    d = Downloader(conns=conns, use_proxy=use_proxy, mirror=mirror, verbose=verbose)
    out = []
    try:
        for i, u in enumerate(urls, 1):
            if verbose:
                print("[%d/%d] %s" % (i, len(urls), u), flush=True)
            r = d.download(u, out_dir, on_progress=on_progress)
            out.append(r)
            if verbose:
                if r["ok"]:
                    print("  ✔ %s  %s  %s  %s/s" % (
                        os.path.basename(r["path"]), fmt_dur(r["dur"]),
                        fmt_size(r["size"]), fmt_size(r["avg"])), flush=True)
                else:
                    print("  ✘ 失败：%s" % r["error"], flush=True)
    finally:
        d.close()
    return out
