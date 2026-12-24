# -*- coding: utf-8 -*-
"""
下载引擎 · aria2 RPC 控制器
- 启动/关闭本目录 aria2/aria2c.exe 的 RPC 守护进程
- add_uri：单文件多连接分段（split / max-connection-per-server）
- 多源：同一文件的多个镜像 URL 一起喂给 aria2，按 mirror 并发拉
- 进度：tell_status 轮询
- Clash 节点：读延迟、切节点、测速选最快（走 mihomo 命名管道 API）
不依赖第三方库；纯标准库 + Windows 命名管道（win32file 可选）。
"""
import os
import sys
import json
import time
import socket
import random
import string
import subprocess
import urllib.request
import urllib.parse

# 打包成单文件 exe 后，数据文件解压在 sys._MEIPASS；源码运行时就在本目录。
# 注意区分两处：
#   _RES_DIR  只读资源（aria2c.exe 等，随 exe 打包）
#   _EXE_DIR  可写状态目录（.part/.dltask.json 放这里，exe 所在目录）
def _res_dir():
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return sys._MEIPASS
    return os.path.dirname(os.path.abspath(__file__))


def _exe_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


HERE = _res_dir()
ARIA_EXE = os.path.join(HERE, "aria2", "aria2c.exe")

# Clash Verge Rev 的 mihomo 命名管道（TK 这台机固定）
NYM_PIPE = (r"\\.\pipe\verge-mihomo-production-"
            r"250d9d23404c0cdb0748db563c72408d3da46ec506d054f583bafac34525e392")
NYM_SECRET = "set-your-secret"
NODE_GROUP = "🔰 节点选择"       # 真正决定出口的 selector 组
AUTO_GROUP = "♻️ 自动选择"       # url-test 组，用来拿延迟排名

DEFAULT_PROXY = "http://127.0.0.1:7897"

# GitHub 加速镜像（2026-12 实测仍可用：返回 206/正常大小）。
# 用法：镜像前缀 + 原始 github.com 完整 URL。
GITHUB_MIRRORS = [
    "https://gh-proxy.com/",
    "https://ghproxy.net/",
    "https://ghproxy.com/",
]


def is_github(url):
    return "github.com/" in url or "githubusercontent.com/" in url


def github_mirrors(url):
    """给一个 GitHub 资源 URL，返回它的镜像 URL 列表（不含原始）。"""
    if not is_github(url):
        return []
    return [m + url for m in GITHUB_MIRRORS]


def guess_name(url):
    """从 URL 猜文件名（去掉 query / 站内路径末段）。"""
    path = urllib.parse.urlparse(url).path
    name = os.path.basename(path) or "download.bin"
    if "?" in name:
        name = name.split("?")[0]
    return name or "download.bin"


# ---------------------------------------------------------------- aria2
def _free_port():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def _rand_secret(n=16):
    return "".join(random.choice(string.ascii_letters + string.digits) for _ in range(n))


class Aria2Engine:
    """管理 aria2c RPC 进程 + 发 JSON-RPC 请求。"""

    def __init__(self, exe=ARIA_EXE, port=None, secret=None):
        self.exe = exe
        self.port = port or _free_port()
        self.secret = secret or _rand_secret()
        self.proc = None

    # ---- 进程 ----
    def start(self):
        if self.proc and self.proc.poll() is None:
            return
        if not os.path.exists(self.exe):
            raise FileNotFoundError("找不到 aria2c.exe：" + self.exe)
        args = [
            self.exe,
            "--enable-rpc",
            "--rpc-listen-port=%d" % self.port,
            "--rpc-listen-all=false",
            "--rpc-secret=%s" % self.secret,
            "--continue=true",
            "--file-allocation=none",
            "--auto-file-renaming=false",
            "--allow-overwrite=false",
            "--max-concurrent-downloads=5",
            "--max-connection-per-server=16",
            "--split=16",
            "--min-split-size=1M",
            "--connect-timeout=15",
            "--timeout=15",
            "--max-tries=5",
            "--retry-wait=2",
            "--summary-interval=0",
            "--console-log-level=error",
            "--no-conf=true",
        ]
        cf = subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
        self.proc = subprocess.Popen(args, stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL, creationflags=cf)
        # 等 RPC 就绪
        for _ in range(50):
            try:
                self.rpc("aria2.getVersion", [])
                return
            except Exception:
                time.sleep(0.1)
        raise RuntimeError("aria2 RPC 启动超时")

    def stop(self):
        if self.proc and self.proc.poll() is None:
            try:
                self.rpc("aria2.shutdown", [])
            except Exception:
                pass
            time.sleep(0.3)
            try:
                self.proc.terminate()
            except Exception:
                pass
        self.proc = None

    # ---- RPC ----
    def rpc(self, method, params):
        body = json.dumps({"jsonrpc": "2.0", "id": "x",
                           "method": method,
                           "params": ["token:%s" % self.secret] + params}).encode()
        req = urllib.request.Request("http://127.0.0.1:%d/jsonrpc" % self.port,
                                     data=body, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=15) as r:
            obj = json.loads(r.read())
        if "error" in obj:
            raise RuntimeError(obj["error"].get("message", "rpc error"))
        return obj.get("result")

    # ---- 下载控制 ----
    def add_uri(self, uris, out_dir, out_name, conns=16, proxy=None, headers=None):
        opts = {
            "dir": out_dir,
            "out": out_name,
            "split": str(max(1, conns)),
            "max-connection-per-server": str(max(1, conns)),
            "min-split-size": "1M",
            "continue": "true",
            "file-allocation": "none",
        }
        if proxy:
            opts["all-proxy"] = proxy
        if headers:
            opts["header"] = headers
        if isinstance(uris, str):
            uris = [uris]
        return self.rpc("aria2.addUri", [uris, opts])

    def tell(self, gid, keys=None):
        keys = keys or ["gid", "status", "totalLength", "completedLength",
                        "downloadSpeed", "files", "errorMessage", "errorCode",
                        "connections", "numSeeders"]
        return self.rpc("aria2.tellStatus", [gid, keys])

    def global_stat(self):
        return self.rpc("aria2.getGlobalStat", [])

    def remove(self, gid):
        try:
            self.rpc("aria2.forceRemove", [gid])
        except Exception:
            pass


# ---------------------------------------------------------------- Clash / mihomo
class Mihomo:
    """通过命名管道读代理组、切节点、拿延迟。非 Windows 或没装 Clash 时自动降级。"""

    _lock = __import__("threading").Lock()   # 命名管道实例有限，必须串行访问

    def __init__(self, pipe=NYM_PIPE, secret=NYM_SECRET):
        self.pipe = pipe
        self.secret = secret

    def available(self):
        if sys.platform != "win32":
            return False
        try:
            import win32file
            h = win32file.CreateFile(self.pipe,
                                     win32file.GENERIC_READ | win32file.GENERIC_WRITE,
                                     0, None, win32file.OPEN_EXISTING, 0, None)
            win32file.CloseHandle(h)
            return True
        except Exception:
            return False

    def _open(self, timeout=8):
        """打开管道，遇 ERROR_PIPE_BUSY(231) 稍等重试。"""
        import win32file
        import pywintypes
        deadline = time.time() + timeout
        while True:
            try:
                return win32file.CreateFile(self.pipe,
                                            win32file.GENERIC_READ | win32file.GENERIC_WRITE,
                                            0, None, win32file.OPEN_EXISTING, 0, None)
            except pywintypes.error as e:
                if e.args and e.args[0] == 231 and time.time() < deadline:
                    time.sleep(0.15)
                    continue
                raise

    def _api(self, method, path, body=None, timeout=8):
        """通过命名管道发一条 HTTP/1.1 请求。
        关键：按 Content-Length / chunked 精确读取，绝不死等 EOF（否则会挂起）。"""
        import win32file
        with Mihomo._lock:
            h = self._open(timeout)
            try:
                hdr = (f"{method} {path} HTTP/1.1\r\nHost: localhost\r\n"
                       f"Authorization: Bearer {self.secret}\r\nConnection: close\r\n")
                data = b""
                if body is not None:
                    data = json.dumps(body).encode()
                    hdr += (f"Content-Type: application/json\r\n"
                            f"Content-Length: {len(data)}\r\n")
                hdr += "\r\n"
                win32file.WriteFile(h, hdr.encode() + data)

                # 1) 先读到 header 结束
                buf = b""
                deadline = time.time() + timeout
                while b"\r\n\r\n" not in buf:
                    if time.time() > deadline:
                        raise TimeoutError("mihomo 响应超时(header)")
                    try:
                        x = win32file.ReadFile(h, 65536)[1]
                    except Exception:
                        x = b""
                    if not x:
                        break
                    buf += x
                    if len(buf) > 8 << 20:
                        break

                head, sep, rest = buf.partition(b"\r\n\r\n")
                head_l = head.decode(errors="ignore").lower()

                if "transfer-encoding: chunked" in head_l:
                    b = rest
                    out = b""
                    while True:
                        while b"\r\n" not in b:
                            if time.time() > deadline:
                                raise TimeoutError("mihomo 响应超时(chunk)")
                            try:
                                x = win32file.ReadFile(h, 65536)[1]
                            except Exception:
                                x = b""
                            if not x:
                                break
                            b += x
                        line, _, b = b.partition(b"\r\n")
                        try:
                            n = int(line.split(b";")[0], 16)
                        except Exception:
                            break
                        if n == 0:
                            break
                        while len(b) < n + 2:
                            if time.time() > deadline:
                                raise TimeoutError("mihomo 响应超时(chunk-body)")
                            try:
                                x = win32file.ReadFile(h, 65536)[1]
                            except Exception:
                                x = b""
                            if not x:
                                break
                            b += x
                        out += b[:n]
                        b = b[n + 2:]
                    b = out
                else:
                    clen = None
                    for ln in head_l.split("\r\n"):
                        if ln.startswith("content-length:"):
                            try:
                                clen = int(ln.split(":", 1)[1].strip())
                            except Exception:
                                clen = None
                            break
                    b = rest
                    if clen is not None:
                        while len(b) < clen:
                            if time.time() > deadline:
                                raise TimeoutError("mihomo 响应超时(body)")
                            try:
                                x = win32file.ReadFile(h, 65536)[1]
                            except Exception:
                                x = b""
                            if not x:
                                break
                            b += x
                        b = b[:clen]
                return head.decode(errors="ignore"), b.decode(errors="ignore")
            finally:
                win32file.CloseHandle(h)

    def current_node(self, group=NODE_GROUP):
        _, b = self._api("GET", "/proxies/" + urllib.parse.quote(group))
        return json.loads(b).get("now", "")

    def set_node(self, node, group=NODE_GROUP):
        self._api("PUT", "/proxies/" + urllib.parse.quote(group),
                  {"name": node})

    def group_delays(self, group=AUTO_GROUP, test_url="http://www.gstatic.com/generate_204",
                     timeout=3000):
        """返回 [(node, delay_ms)]，按延迟升序，已剔除非节点项。"""
        path = "/group/%s/delay?url=%s&timeout=%d" % (
            urllib.parse.quote(group), urllib.parse.quote(test_url), timeout)
        _, b = self._api("GET", path)
        d = json.loads(b)
        items = [(k, v) for k, v in d.items()
                 if isinstance(v, int) and v > 0 and not k.startswith(("剩余", "距离", "套餐"))]
        items.sort(key=lambda x: x[1])
        return items


def speed_test(proxy=DEFAULT_PROXY, seconds=2.5, url=None,
               test_url=None, timeout=3):
    """通过指定代理下载一小段，测实际速度（KB/s）。返回 None 表示失败。"""
    test_url = url or ("https://registry.npmmirror.com/-/binary/node/"
                       "v20.11.1/node-v20.11.1-win-x64.zip")
    cmd = ["curl", "-sS", "-L", "-o", os.devnull, "--max-time", str(seconds),
           "-r", "0-20000000", "-A", "Mozilla/5.0", "-w", "%{speed_download}",
           "--connect-timeout", "8"]
    if proxy:
        cmd += ["-x", proxy]
    cmd.append(test_url)
    try:
        cf = subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
        r = subprocess.run(cmd, capture_output=True, text=True,
                           timeout=seconds + 8, creationflags=cf)
        v = float(r.stdout.strip() or 0)
        return v / 1024.0 if v > 0 else None
    except Exception:
        return None


if __name__ == "__main__":
    # 自检
    e = Aria2Engine()
    e.start()
    print("aria2 ok, port", e.port)
    print("version", e.rpc("aria2.getVersion", []))
    m = Mihomo()
    print("mihomo available:", m.available())
    if m.available():
        print("current node:", m.current_node())
        d = m.group_delays()
        print("最快5:", d[:5])
    e.stop()
