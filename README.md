# BJD 情报与素体图鉴（BJD Archive & Body Atlas）

在线访问：<https://peipei707.github.io/bjd-body-library/>

借鉴 [figure-news 手办新品日报](https://github.com/peipei707/figure-news) 的「Collector's Archival Atelier」编辑部画册美学与全自动情报流水线，针对 BJD / MJD 行业分散在论坛与多国代理的特点进行了全面重构与深挖升级。

## 核心能力（6 大视图）

1. **新品情报（7 大全球渠道自动日更）**：
   - 自动汇总 **HPOI 娃娃人偶馆（`cat=300`）**、**BJDivas**、**Denver Doll Emporium**、**LegendDoll**、**Alice's Collections**、**BJD Collectasy**、**DollyInsider** 的最新 BJD/MJD 新品。
   - 自动分类为 `整娃·全套 / 单售素体 / 单头·官妆 / 软胶·MJD·盲盒 / 人外·幻想体 / 配件`，自动提取尺寸级、活动折扣与截单日，本地生成 WebP 缩略图彻底消除防盗链裂图。
2. **素体实测图鉴（177 款身体 · 68 品牌）**：
   - 保留原库全部 123 张人工逐张核验的真素体实拍图，新增 2024–2026 热门与经典素体（Imomo Doll、TinyFox、Puyoodoll Kumako、Volks DD-f3 / MDD-f3 / SDM、LoongSoul B-B73-03 / B-B80-01、Ringdoll RGMbody-04/05、SartoriaJ、Maskcat 3.0、UFdoll、Penny's Box Antu、Come4Free Bonnie、Azone PN2 / AZT8-45 / AZO2、Obitsu 22/26/27/48/60、Harmonia bloom、TBLeague、Bimong、Harucasting、PashaPasha 等）。
   - **全维度实测围度**：含头身高、无头身高、**脖围（配头核心）**、肩宽、胸围、腰围、臀围、臂长、腿长、脚长、关节结构、肤色体系、参考单价与配头混搭手记。
   - **脖围速配导航**：一键按脖围档位或自定义 `min–max cm` 区间筛选适配素体，或在详情页点击「找相近脖围素体」。
   - **四体 1:1 比例轮廓与实测对比台**：任意勾选最多 4 款素体，并排渲染 1:1 真实相对身高轮廓图与全维度数值差表。
3. **全球 BJD 论坛深挖**：
   - 自动追踪 **DollDreaming（英）**、**Matériel Céleste（法/欧）**、**BJD-Club（俄/独联体）**、**Den of Angels BJD Wiki**、**Volks Dollfie 官博（日）**、**LegendDoll 官方公告**、**BJDivas 博客**、**Denver Doll 博客**、**BJD Collectasy** 与 **DollyInsider**。
   - 自动标注语种、回复热度与深度标签（`#新品爆料` `#素体与配头` `#肤色与树脂` `#娃社预警` `#展会活动` `#胶皮与MJD`），支持中文要点摘要与可选 LLM 自动翻译。
4. **娃社折扣 · 截单与社区预警**：
   - 聚合 LegendDoll 活跃娃社折扣活动倒计时、临期截单提醒、全新单售素体速报、限量现货与高优先级社区预警（品牌关停动向、工期问题、体妆/物流规则变更）。
5. **品牌图鉴（68 家全球娃社）**：
   - 按产地（中 / 韩 / 日 / 欧美俄）与状态（活跃品牌 / 独立艺术社 / 风险预警 / 经典闭社）检索，展示姐妹社与服饰兼容关系，一键直达该品牌全部素体。
6. **本周 BJD 雷达周报 & 可选 Telegram 晨报推送**：
   - 顶部单行雷达条一键展开图文周报弹窗；配置 GitHub Secrets 后可开启每日 AI 翻译摘要与 Telegram Bot 推送。

## 目录结构

```text
bjd-body-library/
├── scrape.py                 # 7 站 BJD/MJD 新品日抓脚本 → data/releases.csv + thumbs/releases/
├── radar.py                  # 全球论坛深挖 + 活动预警 + 雷达周报 + Telegram 推送
├── build_site.py             # 静态站点构建器 → 根目录 index.html + version.json + thumbs/bodies/
├── scripts/
│   ├── enrich_bodies.py      # 素体围度合并与官方图补齐脚本 → data/bodies.json
│   └── build.py / clean_images.py
├── page/                     # 前端模板、Atelier 样式、交互脚本与品牌别名表
│   ├── template.html
│   ├── app.css
│   ├── app.js
│   ├── aliases.json
│   └── static/
├── data/
│   ├── raw/*.json            # 分区手工维护的素体源数据
│   ├── body_specs_curated.json # 官方/实测围度补充表
│   ├── brands.json           # 68 家全球品牌百科与状态预警
│   ├── bodies.json           # 合并后的 177 款素体数据
│   ├── releases.csv          # 自动采集的 BJD/MJD 新品记录
│   ├── forums.json           # 全球论坛与社区深度情报
│   ├── events.json           # 娃社活动、截单与预警流
│   └── brief.json            # 本周雷达周报数据
├── images/                   # 人工核验的原始素体多视角高清实拍图
├── thumbs/                   # WebP 缩略图缓存（releases / bodies / forums）
├── daily/                    # 每日 Markdown 归档
└── .github/workflows/daily.yml # 北京时间清晨定时抓取与自动发布
```

## 本地运行

```bash
pip install -r requirements.txt
python scripts/enrich_bodies.py   # 汇总素体围度数据
python scrape.py                  # 抓取 7 站近期 BJD/MJD 新品
python radar.py --no-push         # 深挖全球 BJD 论坛、活动与周报
python build_site.py              # 生成 index.html
```

## GitHub Actions 可选密钥配置

在仓库 `Settings → Secrets and variables → Actions` 中可选配置（不配置则自动使用内置规则引擎摘要、不推送）：

- `LLM_API_KEY`（Secret）、`LLM_BASE_URL`、`LLM_MODEL`：开启 OpenAI 兼容模型自动生成中文周报并批量翻译英/法/俄/日论坛帖标题。
- `TELEGRAM_BOT_TOKEN`、`TELEGRAM_CHAT_ID`、`TELEGRAM_THREAD_ID`：每日更新后自动推送 HTML 排版晨报至 Telegram。

## 采集规范

所有采集器均明确标示身份（`bjd-archive/1.0`），严格遵守各站 `robots.txt` 与 `Crawl-delay`（如 DollDreaming 10 秒间隔、HPOI 5 秒间隔），绝不绕过人机验证或登录墙。所有图片版权归原品牌及雕塑师所有。
