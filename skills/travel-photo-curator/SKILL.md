---
name: travel-photo-curator
description: >-
  Organize, rename, analyze, and write up travel photo and video albums using
  full-resolution visual inspection, RAW+JPG pairing, GPS/transit reconstruction
  (including the 2026 China Railway train prefix reform), bill cross-checks,
  and grounded travelogue writing. Use when the user asks to rename photos or
  videos from actual image content, undo a batch rename, reconstruct travel
  routes and transport modes from album GPS/steps/bills, or write a trip
  summary or travelogue.
---

# Travel Photo Curator

整理旅行相册用的三套流程，按需执行，不用每次全跑：

1. **看高清原图命名**（核心）：直接读原图和视频高清关键帧，认清文字、品牌、菜品和展品，统一连拍命名，严格锁步 RAW+JPG 配对，先预览再改名，留好回滚日志。
2. **轨迹与交通复盘**（按需）：结合 GPS、速度段、画面里的站牌/车次/航班线索、步数和账单，还原每天的路线和出行方式。
3. **写旅行总结或长篇行记**（按需）：按真实拍到的画面和时间线写短版总结或逐日长篇游记。

只读当前任务用得上的参考文档即可：
- 命名细则与常见坑：[references/naming-rules.md](./references/naming-rules.md)
- 轨迹复盘、2026 铁路车次新规与账单核对：[references/trajectory-and-bill.md](./references/trajectory-and-bill.md)
- 游记写作提示：[references/travelogue-guide.md](./references/travelogue-guide.md)

---

## 基本安全规则

- **只动根目录原始媒体**：已经分类或人工命名的子文件夹默认跳过，除非用户明确说要一起改。
- **别把相册弄脏**：metadata、关键帧、批次清单、识别结果和回滚日志统一放外部工作目录（例如临时目录或会话 scratch 目录），别放进用户的照片文件夹。
- **RAW 必须跟着 JPG 走**：`.CR3` / `.CR2` / `.ARW` / `.NEF` / `.DNG` / `.RAF` / `.ORF` / `.RW2` / `.PEF` 和同名 `.JPG/.JPEG` 必须始终同前缀，改完后检查 `orphan_raw == 0`。
- **别用低清缩略图凑合**：拼成小格子图的 300px 缩略图根本看不清石碑、门头、杯贴和展签，容易大面积认错。
- **先 dry-run 再执行**：先跑预览确认零漏标、零冲突、Windows 完整路径长度 `< 240`，再加 `--apply`；全程保留日志供 `rollback_rename.py` 随时恢复。

---

## 一、看高清原图命名

细则见 [references/naming-rules.md](./references/naming-rules.md)。

### 1. 扫描元数据和设备时钟

运行 [scripts/scan_metadata.py](./scripts/scan_metadata.py)：

```bash
python <skill_dir>/scripts/scan_metadata.py \
  --dir "<photo_dir>" \
  --work-dir "<work_dir>" \
  --tz-offset 8
```

重点看：照片/视频/RAW 配对数量、有没有孤立 RAW、GPS 覆盖率、不同设备的时钟有没有偏差（发现相机比手机快或慢时提醒用户，别偷偷改原始时间）。如果独立画面超过 200 张，先跟用户报个数再开跑大批量识别。

### 2. 可选：GPS 聚簇参考

有定位时可以跑 [scripts/geocode_clusters.py](./scripts/geocode_clusters.py) 查一下大概位置：

```bash
python <skill_dir>/scripts/geocode_clusters.py \
  --work-dir "<work_dir>" \
  --radius-m 350 \
  --lang zh-CN
```

逆地理编码经常把公园、商场、校门标成旁边的马路名，只拿它当参考线索，别直接当答案。

### 3. 抽视频高清关键帧 + 严格连拍分组

运行 [scripts/prepare_hd_chunks.py](./scripts/prepare_hd_chunks.py)：

```bash
python <skill_dir>/scripts/prepare_hd_chunks.py \
  --dir "<photo_dir>" \
  --work-dir "<work_dir>" \
  --chunk-size 65
```

会给每个视频抽出原尺寸关键帧，并按「同类型、同设备、同横竖比、短时间间隔、高 dHash + HSV 直方图相似度」合并几乎一样的连拍，最后切成 `chunks/chunk_XX.json`。

### 4. 分批直接读高清原图

并行派发子任务（建议每波最多 10 个，每批 60–70 张，每轮并行读 8–10 张原图），把结果写到 `<work_dir>/hd_captions/chunk_XX.json`：

```json
{
  "0000": {
    "caption": "西湖断桥残雪石碑",
    "loc_override": "杭州_西湖断桥"
  }
}
```

核心要求：
1. 直接读 `chunks/chunk_XX.json` 里的原图路径（小字看不清就临时裁一块放大看）。
2. 把看得见的字读全：石碑、匾额、商场和店铺门头、杯贴品名、登机牌、火车水牌、地铁站牌、展签和画作落款。遇到不熟悉的展品或地标主动联网搜一下官方全名；确认不了就客观描述外观，别猜朝代或作者。
3. **同一个东西连拍必须同名**：连续拍同一碗饭、同一杯饮料、同一件文物、同一块牌匾，一律用完全一致的 `caption`，靠秒级时间戳或相机原编号自然区分，别硬编假差异。
4. 默认不卡 8 字限制，也不强行插 `城市_地点_` 中间前缀；视频帧如果是糊掉的地面或鞋尖就照实写。

### 5. 预览校验并执行改名

先跑 dry-run：

```bash
python <skill_dir>/scripts/apply_rename.py \
  --dir "<photo_dir>" \
  --work-dir "<work_dir>"
```

确认无漏标、无空名、无冲突拼接、路径 `< 240` 之后再执行：

```bash
python <skill_dir>/scripts/apply_rename.py \
  --dir "<photo_dir>" \
  --work-dir "<work_dir>" \
  --apply
```

遇到新旧文件名有重叠时脚本会自动走两阶段临时改名。跑完汇报最终数量、孤立 RAW 检查结果（应为 0）、几个代表性修正例子、设备时钟偏移提醒以及回滚日志位置。

需要撤回时运行 [scripts/rollback_rename.py](./scripts/rollback_rename.py)（不加 `--apply` 可先预览）：

```bash
python <skill_dir>/scripts/rollback_rename.py \
  --dir "<photo_dir>" \
  --log "<work_dir>/rename_executed_log.json" \
  --apply
```

---

## 二、轨迹、交通与账单复盘

用户想还原路线、出行方式、核对步数或对账单时：

1. 阅读 [references/trajectory-and-bill.md](./references/trajectory-and-bill.md)（里面含 2026 中国铁路车次新规对照表）。
2. 运行 [scripts/analyze_journey.py](./scripts/analyze_journey.py)：

```bash
python <skill_dir>/scripts/analyze_journey.py \
  --work-dir "<work_dir>"
```

3. 结合 `journey_analysis.txt` 里的移动速度段、过滤掉的 GPS 漂移点、交通线索和常驻住宿点，再联网核对实际铁路时刻表、地铁线路或票种。
4. 用户给了消费账单后，用 Python 汇总核对（别心算），留意地铁日票/七日票这类打包票，清楚标出哪些猜中、哪些反转。

---

## 三、写旅行总结或长篇行记

1. 阅读 [references/travelogue-guide.md](./references/travelogue-guide.md)。
2. 从 `<work_dir>/rename_executed_log.json` 按天梳理实际拍到的画面，把天气光线、展品、猫狗鸟雀、反复出现的小物件、热饭热饮和路上遇到的好事串进去。
3. 用户说不要提的内容（比如消费、省钱门道、具体住址等）彻底拿掉，文字别套模板，写得像跟朋友聊起这趟旅行一样自然。
