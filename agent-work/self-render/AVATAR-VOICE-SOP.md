# 形象与音色 SOP（LiveTalking 版）

依据：LiveTalking 仓库 docs/avatar_api.md 与 config.yaml（2026-12-01 核对源码）。

## 一、客户素材标准（收资料时照这个跟客户说）

**形象视频**（生成数字人形象用）
- 正脸出镜、手机或相机横屏 1080p、光线均匀（脸别一半阴影）
- 时长 **3–5 分钟**，正常语速念稿即可（稿子我们给模板）
- 头部少晃动、不低头看稿太久、嘴部无遮挡、背景简单
- 环境安静（原声可能兼作音色样本）

**声音样本**（仅克隆音色时需要）
- 1 分钟左右清晰录音、无背景音乐、单人说话
- 最佳格式 wav / 16kHz / 单声道；手机录音也可先试

**产品资料**：名称、价格、规格、卖点、发货售后口径（同 Vidu 时期要求不变）。

## 二、形象生成流程（我方操作）

1. LiveTalking 服务在跑（端口 8010）
2. 上传生成：`POST /api/avatar`（multipart）
   - `avatar_id` = 客户编号（如 client-shop-a）
   - `model` = `musetalk`（主选，口型最好；`version=v15`）
   - `video_file` = 客户视频
3. 轮询 `GET /api/avatar/task/{task_id}` 直到 `status=completed`（progress 100）
4. 看缩略图 `GET /api/avatar/{avatar_id}/thumbnail` 做第一眼质检

生成物落在服务端 `data/avatars/<avatar_id>/`。一台 LT 服务可存多个客户形象，
开播时按会话切换（页面 `/index.html?avatar=<avatar_id>` 连接即可），模型必须同族（都用 musetalk 生成）。

## 三、质检清单（生成后必查，不合格重录素材）

- 脸缘有没有抖动/撕裂、牙齿是否糊成一片
- 口型与语音对齐（拿一句带数字的话试：价格播报最容易露馅）
- 眨眼、头部微动是否自然，有没有「贴纸感」
- 长句（30 字以上）连说时下巴区域是否崩坏

## 四、音色路线（二选一，建客户实例时定）

- **A. 系统音色（立即可用）**：LiveTalking 配置 `tts: edgetts`，按客户性别/风格选现成音色；桥侧 `livetalking.voice` 可指定。适合赶交付。
- **B. 克隆音色（客户本人声）**：配置 `tts: cosyvoice` + `REF_FILE`（样本 wav）+ `REF_TEXT`（样本逐字稿）。注意：这是 **服务端级配置** — 一台 LT 服务同时只挂一个克隆声。多客户都要克隆声时，按客户各开一个 LT 实例（端口 8010/8011…，桥实例的 `livetalking.base` 一一对应）。

## 五、和桥的衔接

- 场控在 LT 页面点 Connect（带上该客户的 avatar 参数）→ 桥自动发现会话 → 舞台点「开始连线」
- 弹幕、打字问答、礼物感谢都已接通 LT 投递（2026-12-01 本地端到端实测通过）
