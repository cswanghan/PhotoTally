<h1 align="center"><img src="docs/banner.svg" width="100%" alt="PhotoTally — Check what made it across"></h1>

[![CI](https://github.com/cswanghan/PhotoTally/actions/workflows/ci.yml/badge.svg)](https://github.com/cswanghan/PhotoTally/actions/workflows/ci.yml) · [English](README.en.md) · [MIT](LICENSE)

换完手机，照片数量相近，实况视频还在吗？**PhotoTally 对照两份本地相册导出，找出需要复查的文件。** 改了名的原件仍能匹配，重复文件按份数核对。同名但内容不同、疑似只剩照片或视频、动态照片的视频段可能被截断，都会单独列出。

全程在本机运行，无需账号、网络或第三方 Python 包。工具只读取输入目录，不移动、修复或删除媒体。

## 先试一次

下载并解压[项目源码](https://github.com/cswanghan/PhotoTally/archive/refs/heads/main.zip)，在解压后的项目根目录打开终端。需要 Python 3.10 或更新版本。Windows 可将 `python3` 换成 `py -3`。

```sh
python3 -m phototally demo -o demo-output --open
```

演示使用[原创帆船动画](phototally/example)生成两份小相册，包含一张故意截短的动态照片。报告应显示 **8 个原始文件、6 个目标文件、3 个内容一致、5 项待复核**。在“全部”里搜 `Trip.jpg`，能看到它原来的名字 `Sunset.jpg`。展开 `IMG_0001.MOV` 可看到只剩下的照片。

<details>
<summary>查看示例报告截图</summary>

![PhotoTally 中文报告，显示未找到的实况视频、疑似截断的动态照片和副本减少](docs/report-zh.png)

</details>

## 核对你的相册

1. 将两份**已完整下载、解压**的导出放在不同目录，例如 Mac「照片」的未修改原片与 Google Takeout。多卷导出分别解到子目录，避免同名文件相互覆盖。不要直接扫描正在同步的照片库。
2. 将下面的两个路径替换为你的目录。第一份是要保留的原始版本，第二份是待检查的目标版本。`-o` 后面指定一个位于两者之外、尚未创建的目录。

```sh
python3 -m phototally compare "/Volumes/Backup/Originals" "/Volumes/Backup/Takeout" -o comparison --open
```

3. 打开 `comparison/index.html`。先处理未核对项，再看“动态与配对”。点击任意记录查看建议、相对路径与 SHA-256。点“导出筛选结果”可保存当前所有匹配行的 JSON。完整清单保存在 `comparison/audit.json`。

**先保留原件。** “未找到”表示在已成功读取的文件里找不到相同内容，可能是重新编码、导出不完整或转成了另一种封装。两份导出都缺少的照片无法发现。报告仅包含相对路径和核对信息，但文件名和指纹仍可能泄露隐私。

## 怎么读结果

| 提示 | 判断依据与复查动作 |
| --- | --- |
| 内容一致 | 大小和完整文件 SHA-256 相同。一对一分配，优先相同路径、其次文件名。移动或改名仍可匹配。 |
| 副本减少 | 原始存在多份相同内容，目标副本较少。检查相册归属与去重行为。 |
| 同名内容不同 / 可能转码 | 相同相对路径，或尚未匹配的同类媒体中仅有一对主名相同。扩展名改变是转码线索，元数据改写也会改变字节。 |
| 疑似只剩照片或视频 | 原始目录内唯一的同主名 JPG/HEIC 与 MOV 组成候选对。配对分散、仅找到一半、独立 MOV 含实况标记也会提醒。 |
| 可能合并 / 拆分 | 候选实况对与同主名动态 JPEG 互换时，检查是否改成了单文件或双文件。识别常见 `.MP`、`_MP` 后缀。需实际播放确认。 |
| 视频段异常 | JPEG 的 XMP 声明了动态视频，尾部范围或 MP4 顶层结构却不符。建议重新下载，并与原设备对照。 |

报告按**文件**计数。匹配率是原始目录中成功读取的媒体里，找到等大小、等摘要副本的比例。配对分离等风险即使字节一致也会进入待复核列表。仅目标存在的文件默认单列。

## 范围与限制

- 按[扩展名表](phototally/audit.py)筛选常见照片、RAW 和视频。每次最多读取 1 MiB 用于计算摘要，清单与报告占用的内存随文件数增长。不解析 ZIP、JSON 旁车、相册分组或编辑历史。零字节、不可读、扫描中改变的文件和链接会标为未核对。
- 配对依据文件名和线索。MOV 实况检查只搜索两个 QuickTime 元数据键名，不验证配对 ID。动态视频检查限标准 JPEG XMP 与旧版 MicroVideo，检查 `ftyp`、`moov` 和 `mdat` 的边界，不解码音视频。Samsung SEF 声明可能标为待验，HEIC / AVIF 等仍按文件内容核对。
- `--lang en` 以英文打开报告，页面可随时切换语言。省略 `--open` 就不启动浏览器。正常完成返回 0，加 `compare --strict` 后发现待复核项返回 1。输入错误、输出冲突或没有可读原始媒体返回 2。

## 验证与参与

```sh
python3 -m unittest discover -s tests -v
```

测试覆盖重复副本、交换文件名、Unicode、模糊候选、动态 JPEG 截断、报告注入与目录保护。内置演示不依赖 FFmpeg。只有重新绘制[演示素材](tools/draw_example.py)时才需要带 libx264 的 FFmpeg。欢迎提交最小合成样例，不要上传私人照片或完整报告。

## 设计依据

Apple 说明[导出实况原件会产生照片与视频](https://support.apple.com/guide/photos/pht6e157c5f/mac)，[跨服务转移未必保留所有格式](https://support.apple.com/en-us/118257)。Google 说明[导出时系统时间戳可能变化，部分元数据另存为 JSON](https://support.google.com/photos/answer/3024190?hl=en)，所以时间戳不用于判定内容相同。视频范围检查参照 [Android Motion Photo 规范](https://developer.android.com/media/platform/motion-photo-format)。[immich-go #1473](https://github.com/simulot/immich-go/issues/1473) 记录了多卷导出中同路径不同内容的案例。
