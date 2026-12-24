# -*- coding: utf-8 -*-
r"""
dl —— 多连接分段下载命令行
用法：
  dl <链接> [更多链接...]
  dl <链接> --dir D:\某处 --conns 16 --no-proxy
  dl a.zip b.zip c.zip           # 多个链接，串行下载
  dl -o 结果.txt <链接>          # 指定保存文件名（仅单链接时）
选项：
  --dir DIR       保存目录（默认系统「下载」文件夹）
  --conns N       每文件并发连接数（默认 16）
  --no-proxy      不走 Clash 代理（直连）
  --no-mirror     关闭 GitHub 自动多镜像
  -o, --out NAME  指定保存文件名（仅单链接）
  -q, --quiet     安静模式（只打印结果）
  -h, --help      显示帮助
"""
import os
import sys
import argparse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import dlcore


def _default_dir():
    tk_dir = r"D:\EDGE下载文件夹"
    if os.path.isdir(tk_dir):
        return tk_dir
    home = os.path.expanduser("~")
    for cand in (os.path.join(home, "Downloads"), os.path.join(home, "下载")):
        if os.path.isdir(cand):
            return cand
    return os.path.join(home, "Downloads")


def _progress(done, total, speed, name):
    if total:
        pct = done / total * 100.0
        bar_n = int(pct // 4)
        bar = "█" * bar_n + "░" * (25 - bar_n)
        sys.stdout.write("\r  %s %5.1f%%  %s / %s  %s/s   " % (
            bar, pct, dlcore.fmt_size(done), dlcore.fmt_size(total),
            dlcore.fmt_size(speed)))
    else:
        sys.stdout.write("\r  已下载 %s  %s/s   " % (
            dlcore.fmt_size(done), dlcore.fmt_size(speed)))
    sys.stdout.flush()


def main():
    ap = argparse.ArgumentParser(add_help=False, description="dl 多连接分段下载器")
    ap.add_argument("urls", nargs="*", help="下载链接")
    ap.add_argument("--dir", default=_default_dir(), help="保存目录")
    ap.add_argument("--conns", type=int, default=16, help="并发连接数")
    ap.add_argument("--no-proxy", action="store_true", help="直连（不走代理）")
    ap.add_argument("--no-mirror", action="store_true", help="关闭 GitHub 多镜像")
    ap.add_argument("-o", "--out", default=None, help="保存文件名（仅单链接）")
    ap.add_argument("-q", "--quiet", action="store_true", help="安静模式")
    ap.add_argument("-h", "--help", action="store_true", help="显示帮助")
    args = ap.parse_args()

    if args.help or not args.urls:
        print(__doc__)
        return 0 if (args.help and not args.urls) else 2

    urls = [u.strip() for u in args.urls if u.strip()]
    verbose = not args.quiet
    if verbose:
        print("保存到：%s" % args.dir)
        print("连接数：%d ｜ 代理：%s ｜ GitHub多镜像：%s" % (
            args.conns, "关" if args.no_proxy else "开",
            "关" if args.no_mirror else "开"))

    # 单链接 + 指定文件名：先下到临时名再改名
    if args.out and len(urls) == 1:
        target = os.path.join(args.dir, args.out)
        tmpdir = args.dir
        d = dlcore.Downloader(conns=args.conns, use_proxy=not args.no_proxy,
                              mirror=not args.no_mirror, verbose=verbose)
        try:
            r = d.download(urls[0], tmpdir,
                           on_progress=(None if args.quiet else _progress))
        finally:
            d.close()
        if not args.quiet:
            sys.stdout.write("\n")
        if r["ok"]:
            got = r["path"]
            try:
                if os.path.abspath(got) != os.path.abspath(target):
                    if os.path.exists(target):
                        os.remove(target)
                    os.replace(got, target)
                    r["path"] = target
            except Exception as ex:
                print("注意：改名失败(%s)，文件仍在 %s" % (ex, got))
            print("✔ %s  %s  %s  %s/s" % (os.path.basename(r["path"]),
                  dlcore.fmt_dur(r["dur"]), dlcore.fmt_size(r["size"]),
                  dlcore.fmt_size(r["avg"])))
            return 0
        print("✘ 失败：%s" % r["error"])
        return 1

    d = dlcore.Downloader(conns=args.conns, use_proxy=not args.no_proxy,
                          mirror=not args.no_mirror, verbose=verbose)
    ok = 0
    try:
        for i, u in enumerate(urls, 1):
            if verbose:
                print("\n[%d/%d] %s" % (i, len(urls), u))
            r = d.download(u, args.dir,
                           on_progress=(None if args.quiet else _progress))
            if not args.quiet:
                sys.stdout.write("\n")
            if r["ok"]:
                ok += 1
                print("✔ %s  %s  %s  %s/s" % (os.path.basename(r["path"]),
                      dlcore.fmt_dur(r["dur"]), dlcore.fmt_size(r["size"]),
                      dlcore.fmt_size(r["avg"])))
            else:
                print("✘ %s 失败：%s" % (u, r["error"]))
    finally:
        d.close()

    if verbose and len(urls) > 1:
        print("\n完成 %d/%d" % (ok, len(urls)))
    return 0 if ok == len(urls) else 1


if __name__ == "__main__":
    sys.exit(main())
