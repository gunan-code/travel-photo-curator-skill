# travel-photo-curator-skill

整理旅行相册用的 Skill。

起因挺简单：出门玩完回来文件夹里躺着几千张照片、RAW 和视频，想让 AI 帮忙批量命名，结果市面上的脚本基本只会拿 GPS 去查附近路名，出来一堆「XX路_浅灰石碑」「XX路_奶茶」——甚至缩略图太糊，连石头上明明写着公园名都认不出来，连拍同一碗饭还给你硬编三个菜名。

折腾完一趟三千多张照片的真实旅行之后，把顺手的脚本和踩过的坑整理成了这个 Skill，顺便加上了**轨迹/交通复盘**和**游记整理**。支持 Antigravity、Claude Code、Codex、Cursor 等支持 Agent Skills 的工具。

[中文](#里面有什么) | [English](#english)

---

## 里面有什么

一共三件事，按需触发，不用每次全跑：

1. **看高清原图给照片和视频命名**
   - 不看模糊缩略图。先给视频抽原尺寸关键帧，再把几乎一模一样的连拍并成一组（阈值卡得比较严，免得把两件不同的东西混在一起），最后分批直接读高清原图。
   - 画面里有字就老老实实读出来：公园石碑、古建匾额、商场和店铺门头、奶茶杯贴、登机牌、火车水牌、地铁站牌、博物馆展签。遇到不认识的文物或画作，会去搜一下官方全名，搜不到就如实描述长什么样，不瞎编。
   - 同一碗饭、同一杯饮料、同一件文物连着拍了好几张，就老老实实用同一个名字，靠时间戳或者相机原本的四位编号区分，不为了“不重名”硬造词。
   - `.JPG` 和配套的 `.CR3 / .ARW / .NEF / .DNG / .RAF / .ORF / .RW2 / .PEF` 严格同名配对，重完名不会出现孤立 RAW。
   - 如果相机时间跟手机对不上（比如机身时钟快了十分钟），会提醒你，但不会擅自改原时间。
   - 默认先跑 dry-run 看一眼预览和路径长度，没问题再改名；改名日志单独放在工作目录，不往相册里塞杂文件，后悔了随时一键还原。

2. **顺着照片和账单复盘路线与交通方式**
   - 结合 GPS、移动速度、漂移点过滤，以及照片里拍到的登机牌、火车水牌、地铁站台、公交站牌等线索，还原每天去了哪、住在哪、怎么过去的。
   - 已跟进 **2026 版中国铁路车次新规**（区分 2026 年 11 月底普速 `Z / N / V` 切换和 12 月底动车组 `X / G / T / K / D / C / S` 新字头，不会把改名后的 `T / K` 动车组和旧普速搞混）。
   - 如果你后面再补上步数或消费账单，也能逐笔对齐核验，顺便算清楚地铁几日票到底值没值。

3. **写旅行总结或长篇行记**
   - 根据整理好的时间线和真实画面细节写游记，想要发朋友圈的短版或者逐日记录的长版都行。不想提消费、住址或哪段隐私，提前说一声就会全部略掉。

## 改完大概长这样

| 常见坑（只看定位或低清缩略图） | 实际跑下来的效果 |
| :--- | :--- |
| `IMG_1024.JPG` + `IMG_1024.CR3` | `20261001_142010_故宫太和殿丹陛云龙御路_1024.JPG` / `.CR3` |
| `20261002_115809_某路_浅灰石碑.jpg` | `20261002_115809_西湖断桥残雪石碑.jpg` |
| 同一碗面连拍三张编出三个菜名 | 三张都叫 `红烧牛肉面配溏心蛋`，按秒数排在一起 |
| `20261003_155143_博物馆_青铜器.jpg` | `20261003_155143_长信宫灯.jpg` |
| `20261004_104459_奶茶杯贴.jpg` | `20261004_104459_某品牌冰美式热饮杯贴.jpg` |

## 文件结构

```text
travel-photo-curator-skill/
├── README.md
├── LICENSE
├── requirements.txt
└── skills/
    └── travel-photo-curator/
        ├── SKILL.md
        ├── references/
        │   ├── naming-rules.md         # 看图、读字、连拍一致性和命名规则
        │   ├── trajectory-and-bill.md  # 轨迹交通复盘、2026 铁路车次表与账单核对
        │   └── travelogue-guide.md     # 游记写法和避坑提示
        └── scripts/
            ├── scan_metadata.py        # 扫 EXIF、ffprobe、GPS、RAW 配对
            ├── geocode_clusters.py     # GPS 聚簇 + Nominatim 逆地理编码（带缓存）
            ├── prepare_hd_chunks.py    # 视频高清抽帧、连拍分组、切分看图批次
            ├── apply_rename.py         # dry-run 校验、RAW 同名同步、两阶段安全改名
            ├── rollback_rename.py      # 按日志原样回滚
            └── analyze_journey.py      # 逐日轨迹、交通线索提取和里程分类
```

## 怎么装

需要 **Python 3.10+** 和 **[FFmpeg / ffprobe](https://ffmpeg.org/)**。

```bash
pip install -r requirements.txt
```

把 `skills/travel-photo-curator` 放到对应的 skills 目录就行：
- **Antigravity 全局**：`~/.gemini/config/skills/travel-photo-curator`
- **项目里用（Antigravity / Claude Code / Codex / Cursor 通用）**：`.agents/skills/travel-photo-curator`（或 `.claude/skills/travel-photo-curator`）
- 或者直接用：

```bash
npx skills add gunan-code/travel-photo-curator-skill
```

## 怎么用

把相册文件夹作为工作区打开，直接跟 AI 说人话就行：

- 「帮我把文件夹里的照片和视频按原图内容命名，保留日期和 RAW 配对」
- 「结合定位和我的步数，算算我这几天每天怎么走的、坐了哪些交通工具」
- 「帮我整理成一篇逐日长篇游记，不要提花了多少钱」
- 「把刚才的改名全部恢复回去」

## 关于安全与隐私

- 扫描、抽帧、改名和回滚都在本机跑；只有在查 GPS 地名（OpenStreetMap Nominatim）或者查陌生文物资料时才会联网。
- 默认只动根目录下的原始媒体，已经分类好的子文件夹不会碰。
- 中间数据和回滚日志都放在外部工作目录，不会混进相册里。

---

## English

A practical Agent Skill for organizing travel photo and video folders, distilled from curating a real 3,700+ file trip album.

It skips blurry contact-sheet thumbnails and reads **full-resolution originals** (plus native-res video keyframes) in parallel batches, so signs, plaques, brand cups, transit boards, and museum labels are actually readable. Consecutive shots of the same subject keep the same honest name, RAW+JPG pairs stay locked together, dry-run checks run before any rename, and every change can be rolled back in one command.

It also includes optional helpers to reconstruct daily routes and transport modes (updated for the **2026 China Railway train prefix reform**: `X / G / T / K / D / C / S / Z / N / V / Y`), reconcile step counts and spending bills, and write grounded trip summaries or long-form travelogues.

```bash
pip install -r requirements.txt
# Copy skills/travel-photo-curator to ~/.gemini/config/skills/ or .agents/skills/
```

## License

[MIT](./LICENSE)
