# Travel Photo Curator Skill

> **旅行相册整理 Agent Skill（开源）** — 让 AI 编程助手像真人朋友一样，逐张看清高清原图里的字牌、品牌、菜品与博物馆文物，安全重命名整个旅行相册（含 RAW+JPG 严格配对与一键回滚），还能结合 GPS 轨迹、车票/地铁线索和账单还原完整行程，并生成有温度的长篇旅行游记。

[English](#english) | [中文说明](#中文说明)

---

## 中文说明

### 为什么做这个 Skill？

大多数自动相册命名脚本只会把 EXIF 里的坐标丢给地图接口，拼出一堆生硬甚至错误的路名（比如把「XX公园」标成隔壁道路名，把同一碗饭的 3 张连拍硬编成 3 道不同菜，或者把低清缩略图里的动漫周边误认成打火机）。

这个 Skill 总结了一套经过 **3,700+ 张真实旅行照片/RAW/视频实战打磨** 的完整工作流，包含**三大能力模块**：

1. **高清原图逐张智能命名（Core）**
   - **拒看低清缩略图**：强制提取视频原尺寸高清关键帧、按严格感知哈希 + 颜色直方图 + 拍摄时间间隔聚类近重复连拍，再分批并行直接读取**全分辨率原图**。
   - **读字 + 联网核实**：精准辨认公园石碑、古建匾额、商场与店铺招牌、饮品杯贴、登机牌/火车水牌、地铁站牌与博物馆展签，对不熟悉的文物/画作主动联网核实官方全名。
   - **同主体严格一致**：连拍同一碗饭、同一杯饮品、同一件文物必须统一命名，靠时间戳或相机原编号自然区分，绝不为了“不重名”胡编乱造。
   - **相机生态友好**：自动识别 `CR3/CR2/ARW/NEF/DNG/RAF/ORF/RW2` 等 RAW 文件并与同名 JPG 锁步重命名（零孤立 RAW），自动检测相机与手机时钟偏移，支持 dry-run 审计、Windows 路径长度校验、两阶段无冲突原子重命名及**一键无损回滚**。
2. **行程轨迹与交通出行复盘（Optional）**
   - 结合照片 GPS、速度段划分、站牌/登机牌/列车水牌线索，自动还原跨城大交通、住宿锚点与逐日市内出行方式；支持结合步数与消费账单做交叉核验（甚至能核出地铁定期票有效期与逐段车费对齐）。
3. **长篇 / 朋友圈旅行游记生成（Optional）**
   - 基于已命名的真实画面与时间脉络，撰写克制、真实、细节丰满的逐日长篇行记或精简版朋友圈总结，支持按需隐藏隐私或开销信息。

### 命名效果对比

| 常见坑（仅靠定位 / 低清缩略图） | 本 Skill（读高清原图 + 同主体一致 + 联网核实） |
| :--- | :--- |
| `IMG_1024.JPG` / `IMG_1024.CR3` | `20261001_142010_故宫太和殿丹陛云龙御路_1024.JPG` / `.CR3` |
| `20261002_115809_某街道_浅灰石碑.jpg` | `20261002_115809_西湖断桥残雪石碑.jpg` |
| 连拍同一碗饭编出 3 个不同菜名 | 3 张全部统一为 `红烧牛肉面配溏心蛋`，按秒级时间戳自然排列 |
| `20261003_155143_博物馆_青铜器.jpg` | `20261003_155143_长信宫灯.jpg` |
| `20261004_104459_奶茶杯贴.jpg` | `20261004_104459_某品牌冰美式热饮杯贴.jpg` |

### 目录结构

```text
travel-photo-curator-skill/
├── README.md
├── LICENSE
├── requirements.txt
└── skills/
    └── travel-photo-curator/
        ├── SKILL.md                      # 核心 Skill 指南（符合 Agent Skills 规范）
        ├── references/
        │   ├── naming-rules.md           # 原图看图、OCR、连拍一致性、命名规范与避坑细则
        │   ├── trajectory-and-bill.md    # 轨迹复盘、交通推演与账单交叉核验指南
        │   └── travelogue-guide.md       # 长篇/短篇游记写作指南
        └── scripts/
            ├── scan_metadata.py          # 扫描照片 EXIF、视频 ffprobe、RAW 配对与设备时钟检查
            ├── geocode_clusters.py       # GPS 空间聚簇与 Nominatim 逆地理编码（带断点缓存）
            ├── prepare_hd_chunks.py      # 抽取高清视频关键帧、严格连拍去重并切分看图批次
            ├── apply_rename.py           # Dry-run 校验、RAW 同步配对、两阶段安全原子重命名
            ├── rollback_rename.py        # 依据重命名日志一键无损回滚
            └── analyze_journey.py        # 逐日轨迹、交通线索与移动速度段分析
```

### 安装与依赖

#### 1. 环境依赖

- Python 3.10+
- [FFmpeg / ffprobe](https://ffmpeg.org/)（用于读取视频创建时间、时长、GPS 并抽取高清关键帧）
- Python 依赖包：

```bash
pip install -r requirements.txt
```

#### 2. 安装为 Agent Skill

- **Antigravity（全局安装，所有相册目录可用）**：将 `skills/travel-photo-curator` 复制到 `~/.gemini/config/skills/travel-photo-curator`
- **项目级安装（Antigravity / Codex / Cursor / Claude Code 等通用）**：将 `skills/travel-photo-curator` 复制到工作区的 `.agents/skills/travel-photo-curator`（或 `.claude/skills/travel-photo-curator`）
- **使用 `skills` CLI（如已安装）**：

```bash
npx skills add gunan-code/travel-photo-curator-skill
```

### 触发示例

把相册文件夹作为当前工作区打开后，直接对 Agent 说：

- 「帮我把当前文件夹里的旅行照片和视频按原图真实内容全部重命名，记得保留日期和 RAW 配对」
- 「根据这些照片的定位和时间，结合我的步数（XX 步 / XX 公里）帮我复盘每天的路程和交通出行方式」
- 「帮我把这趟旅行整理成一篇完整的逐日长篇游记（不要写消费金额）」
- 「把刚才的重命名全部回滚恢复原名」

### 隐私与安全承诺

- 所有元数据分析、关键帧提取与重命名均在**本地运行**；仅在启用逆地理编码（Nominatim）或对陌生文物联网核实时发起公开查询。
- 每次重命名默认先跑 **dry-run 校验**，并把完整可回滚日志写入独立工作目录（不污染相册文件夹）。
- 默认仅处理根目录原始媒体，自动跳过已整理好的子文件夹。

---

## English

**Travel Photo Curator Skill** is an open-source Agent Skill (compatible with Antigravity, Claude Code, Codex, Cursor, and Gemini CLI) for curating large travel photo & video libraries with human-level precision:

1. **Full-Resolution Visual Naming**: Never guesses from blurry contact sheets. Extracts native-resolution video keyframes, groups strictly near-identical bursts, dispatches parallel full-res inspection batches, reads signs/plaques/brands/museum labels, verifies unfamiliar artifacts via web search, keeps consecutive shots of the same subject consistently named, locks RAW+JPG pairs together (`CR3/ARW/NEF/DNG/...`), enforces dry-run + Windows path safety, and logs everything for one-command rollback.
2. **GPS Trajectory & Transit Forensics**: Reconstructs flights, trains, metro lines, buses, accommodation anchors, and walking mileage from EXIF/ffprobe metadata + visual transit clues, with optional step-count and expense-bill reconciliation.
3. **Travelogue Generation**: Turns your curated album timeline into a vivid day-by-day literary travelogue or concise summary, optionally omitting expenses or sensitive details.

### Quick Start

```bash
pip install -r requirements.txt
# Copy skills/travel-photo-curator to ~/.gemini/config/skills/ or .agents/skills/
```

## License

[MIT](./LICENSE)
