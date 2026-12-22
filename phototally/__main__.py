"""CLI entry point. A report directory must be new and outside both exports."""
import argparse
import json
import sys
import webbrowser
from pathlib import Path

from . import __version__, demo
from .audit import compare


def _inside(path, other):
    return path == other or other in path.parents


def _check_folders(source, target, out):
    for root in (source, target):
        if root.is_symlink() or not root.is_dir():
            raise ValueError(f"Expected a local folder / 需要本地目录 {root}")
    left, right = source.resolve(), target.resolve()
    if _inside(left, right) or _inside(right, left) or left.samefile(right):
        raise ValueError("Choose two separate folders / 两份导出应放在独立目录")
    if any(_inside(out.resolve(), root) for root in (left, right)):
        raise ValueError("Keep the report outside both folders / 报告不能放在导出目录内")


def write_report(report, folder, lang):
    template = Path(__file__).with_name("report.html").read_text(encoding="utf-8")
    with (folder / "audit.json").open("x", encoding="utf-8") as file:
        json.dump(report, file, ensure_ascii=True, indent=2)
    # Paths can contain HTML, newlines, or surrogate escapes. Embed only inert JSON
    # and always insert user-controlled text via textContent in the viewer.
    payload = json.dumps(report, ensure_ascii=True, separators=(",", ":")).replace("<", "\\u003c")
    html = template.replace("__LANG__", lang).replace("__REPORT_DATA__", payload)
    with (folder / "index.html").open("x", encoding="utf-8") as file:
        file.write(html)


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="phototally", description="Offline media transfer audit · 离线相册迁移核对")
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="action", required=True)
    scan = sub.add_parser("compare", help="Compare two exports · 比对两份导出")
    scan.add_argument("source", type=Path, help="Original export · 原始目录")
    scan.add_argument("target", type=Path, help="Destination export · 目标目录")
    scan.add_argument("--strict", action="store_true", help="Exit 1 on review items · 有待复核项时返回 1")
    sample = sub.add_parser("demo", help="Generate a synthetic comparison · 生成示例")
    for command in [scan, sample]:
        command.add_argument("-o", "--output", type=Path, required=True,
                             help="New folder · 全新目录")
        command.add_argument("--lang", choices=("zh", "en"), default="zh", help="Report language")
        command.add_argument("--open", action="store_true", help="Open in browser · 在浏览器打开")
    args = parser.parse_args(argv)
    zh = args.lang == "zh"
    try:
        out = args.output.expanduser()
        if out.exists() or out.is_symlink():
            raise ValueError("Choose a new report folder / 请选择尚不存在的报告目录")
        out = out.resolve()
        if args.action == "demo":
            out.mkdir(parents=True)
            source, target = demo.build(out)
        else:
            source, target = args.source.expanduser(), args.target.expanduser()
            _check_folders(source, target, out)
            out.mkdir(parents=True)
        print("正在核对本地文件…" if zh else "Comparing local files…", file=sys.stderr)

        def progress(side, count):
            label = {"source": "原始", "target": "目标"}[side] if zh else side
            print(f"{label} · {count:,}", file=sys.stderr)

        result = compare(source, target, progress=progress if sys.stderr.isatty() else None)
        write_report(result, out, args.lang)
        s = result["summary"]
        message = ("原始 {source} · 目标 {target} · 字节一致 {exact} · 待复核 {review}"
                   if zh else "Source {source} · Target {target} · Exact {exact} · Review {review}")
        print(message.format(**s))
        report_path = (out / "index.html").resolve()
        print(report_path)
        if args.open:
            webbrowser.open(report_path.as_uri())
        if not s["source"]:
            print("无可读原始媒体，无法判断" if zh else "No readable source media. No verdict.", file=sys.stderr)
            return 2
        if getattr(args, "strict", False) and s["review"]:
            return 1
        return 0
    except (ValueError, OSError, RuntimeError) as error:
        print(f"PhotoTally · {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
