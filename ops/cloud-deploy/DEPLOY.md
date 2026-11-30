# 云主机部署全流程手册 · 数字人直播全链路

- 制定日期：2026-11-30
- 目标环境：**晨涧云 RTX 3090 Windows 云主机**（真实 Windows 桌面、管理员权限、可重启不还原）
- 目标链路：WSL2+Ubuntu → OmniVoice 出声 → 小雅桥+舞台 → 弹幕采集器 → 抖音直播伴侣推流 → 全链路点火验收
- 前置成果：网咖 L1 无声彩排已通过（除语音外全通，见 `~/workspace/cafe-run/RESULT-2026-11-30.md`）；本手册 = PLAN.md 步骤 7–10 + 步骤 9（采集器）+ 步骤 14–16（推流演示）的云上执行版
- 执行者图例：用户本人动手（涉付款、密钥、账号）；Muse 在用户 Chrome/远程桌面旁指挥与代操作；跑本包脚本自动完成；Muse 指挥、用户点一下

---

## 0. 本包内容与云机目录布局

`~/workspace/cloud-deploy/`（部署当天先整包传上云机）：

| 文件 | 用途 |
|---|---|
| `DEPLOY.md` | 本手册 |
| `USER-TODO.md` | 用户专属事项一页纸（租机/Key/登录/产品字段） |
| `precheck-v2.ps1` | 修复版环境预检（只读；v1 的 WSL 判定误报已修，**不要再用 v1**） |
| `wsl-setup.sh` | WSL 内一键装 OmniVoice 环境（幂等） |
| `win-setup.ps1` | Windows 侧一键装桥环境 + 生成 config/key 占位（幂等） |
| `start-all.ps1` | 一键启动：TTS → 桥 → 舞台页 |
| `voices/preset-design/design.json` | 预置 design 型音色（见 §6） |

云机上的目录布局（全程按这个来，脚本默认值与此一致）：

| 路径 | 内容 |
|---|---|
| `C:\deploy\` | 本部署包 |
| `C:\xiaoya\` | 小雅源码（`~/workspace/xiaoya-source/` 整仓拷贝，约 11MB） |
| `C:\xiaoya\voices\preset-design\` | 预置音色（win-setup.ps1 自动从部署包拷入） |
| `C:\danmaku\` | 弹幕采集器（`~/workspace/danmaku-collector/` 整仓拷贝） |
| WSL `~/omnivoice-wsl\` | OmniVoice 上游克隆 + 本项目服务脚本 |

---

## 1. 验机（先租 1 小时，别先包月）

**租机**：按 `USER-TODO.md` 的参数下单：RTX 3090 24GB、Windows 桌面镜像、磁盘 ≥100GB、先租 **1 小时**。下单前在控制台看清两件事并记下来：**关机是否停计费、实例释放规则**（各家口径不同，本手册不替平台下结论）。

**开机后 10 分钟验机清单**（远程桌面进去后逐项过）：

1. 管理员 PowerShell 里跑预检：`powershell -ExecutionPolicy Bypass -File C:\deploy\precheck-v2.ps1`
- 看：显卡 RTX 3090 / 显存 24GB、管理员权限、C 盘剩余 ≥60GB（WSL+环境+10GB 模型+缓存的盘子）
- WSL 一项此时多半提示「未装发行版」——正常，第 2 步才装；**别被 v1 的误报坑第二次，只认 v2**
2. `nvidia-smi` 在 Windows 侧能出 3090（驱动正常）
3. 确认这台机**重启不还原**（云主机一般不会，但要在验机这 1 小时内真重启一次验证——第 2 步装 WSL 本来就要重启，正好一并验掉）

**1 小时验机能下结论的点**：预检全绿 + WSL 装完重启后发行版还在 + WSL 内 `nvidia-smi` 见到 3090。四点全过 → 续租转正式部署；任一不过 → 停机换机型/换商家，不在这台机上耗。

预计耗时：约 10 分钟（不含下单与远程桌面连接）。

---

## 2. 拷文件上云

**约 5–10 分钟**：把三样东西传到云机（远程桌面剪贴板拖拽、网盘中转均可，体积都很小）：

- `cloud-deploy` 整个文件夹 → `C:\deploy\`
- `xiaoya-source` 整个文件夹 → 改名放 `C:\xiaoya\`（里面直接能看到 `src`、`stage`、`config.example.json`）
- `danmaku-collector` 整个文件夹 → 改名放 `C:\danmaku\`

> 注意：传上去的都是**无密钥**的干净文件。两把 Key、抖音 Cookie 永远只在云机本地产生/填入，不经聊天、不经网盘明文传递。

---

## 3. 装 WSL2 + Ubuntu（唯一需要重启的一步）

**约 15–25 分钟（含下载与重启）**：

1. 管理员 PowerShell：`wsl --install -d Ubuntu-22.04`
2. 按提示**重启云机**（云主机重启安全，不还原——已在第 1 步验机范围内）
3. 重启后 Ubuntu 首次启动会让设**用户名和密码**：密码当场记在自己手机里
4. 验证三连（管理员 PowerShell / Ubuntu 内各一处）：
- `wsl -l -v` → Ubuntu-22.04 的 VERSION 是 **2**
- 进 Ubuntu 跑 `nvidia-smi` → 能看到 RTX 3090（GPU 直通成立，OmniVoice 才跑得动）
- 再跑一次 `precheck-v2.ps1` → WSL 一项应变绿

> 网咖那晚的坑（商店通道「拒绝访问」、防火墙服务被锁）是网咖管控软件造成的，云主机正常桌面环境不应出现。若 `wsl --install` 在云机上仍失败，旁路用官方 rootfs 导入（今晚已验证下载链路可通）：下 `https://cloud-images.ubuntu.com/wsl/jammy/current/ubuntu-jammy-wsl-amd64-ubuntu22.04lts.rootfs.tar.gz`（约 325MB）后 `wsl --import Ubuntu-22.04 C:\xiaoya\wsl-ubuntu <tar路径> --version 2`。

---

## 4. WSL 侧一键装 OmniVoice 环境

**约 15–30 分钟**（大头是下载：torch cu130 约 2.5–3GB + flashinfer + 其余依赖，看云机带宽）：

1. 在 Ubuntu 里把脚本拿进来并去掉可能的 Windows 换行：
```bash
cp /mnt/c/deploy/wsl-setup.sh ~/ && sed -i 's/\r$//' ~/wsl-setup.sh
```
2. 跑它（中途 sudo 会要一次 Ubuntu 密码输一下）：
```bash
bash ~/wsl-setup.sh /mnt/c/xiaoya
```
脚本做的事（与 `tools/omnivoice/README.md` 权威步骤同序）：装 uv → apt 装 ffmpeg/git → clone `k2-fsa/OmniVoice` 到 `~/omnivoice-wsl` → `uv venv --python 3.12` → **torch 走 cu130 索引** → flashinfer → requirements.txt → 从 `C:\xiaoya\tools\omnivoice\` 拷 `demo_flashinfer.py` 与 `start_server.sh` 进去 → 设 `HF_ENDPOINT=https://hf-mirror.com`。
3. 幂等：中途失败修因后**直接重跑**，已完成的步会跳过；脚本失败时会打印停在哪一行。
4. 完成标志：结尾打印 torch 版本与 `cuda available: True`。

> 此步**不含** 10GB 模型下载——模型在第一次启动服务时才下（第 6 步），别在这里等。

---

## 5. Windows 侧一键装桥 + 填配置

**约 5–10 分钟 + 填 Key 约 5 分钟**：

1. 若云机没装 Python：先装 `python-3.12.x-amd64.exe`（python.org 官方），**勾 Add python.exe to PATH**；再把 ffmpeg 静态版（gyan.dev essentials zip）解压到 `C:\xiaoya\ffmpeg\`（使 `C:\xiaoya\ffmpeg\bin\ffmpeg.exe` 存在）。
2. 管理员 PowerShell 跑：
```powershell
powershell -ExecutionPolicy Bypass -File C:\deploy\win-setup.ps1
```
它会：建 `C:\xiaoya\.venv` → 清华镜像装 `requirements.txt` → 处理 ffmpeg PATH → 把预置音色拷进 `C:\xiaoya\voices\` → **从模板生成 `config.json`**（已存在则绝不覆盖）并只补三个缺失的 tts 字段（`voices_dir=C:\xiaoya\voices`、`omnivoice_base=http://127.0.0.1:9877`、`voice=preset-design`）→ 建 `key.txt` 占位并**自动打开记事本**。
3. 在记事本里：全选删掉占位行，粘入 **DeepSeek Key**（只一行、`sk-` 开头），Ctrl+S 保存关闭。**不要截图带 Key 的画面发聊天。**
4. 填 Vidu Key：用记事本打开 `C:\xiaoya\config.json`，把 `vidu.api_key` 的占位值换成真 Key（`vda_` 开头）后保存。也可以等桥起来后在舞台页设置里填（页面有 Key 管理区，只显示尾 8 位）——二选一即可。
5. **形象不要在这里填**：模板里的 `vidu.avatar_id` 字段代码根本不读（见避坑 §11-3），形象在第 7 步用舞台页传图/选资产设置。

---

## 6. 预置音色说明（design 型）

- **格式依据**（代码证据：`src/tts/omnivoice.py` 的 `scan_voices()` 与 `DEFAULT_PARAMS`）：`tts.voices_dir` 下每个子文件夹是一只音色；子文件夹里有 `design.json` 即 design 型（按参数设计音色、无需参考音频）。`design.json` 整体被当作合成参数：先与默认参数 `{lang:"Chinese", ns:32, gs:2.0, dn:true, sp:1.0, du:null, pp:true, po:true}` 合并、同名覆盖；其中 `label` 被取作舞台页显示名（不进合成）。design 型合成另经 `/_design_fn` 传 `gender/age/pitch/style/accent/dialect` 六个属性，代码里缺省一律是 `"Auto"`。
- **本包预置**：`voices/preset-design/design.json` 只写了有代码依据的字段——`label` + 公共采样参数（lang/ns/gs/dn/sp/pp/po，与默认值一致，写出来是便于日后调）。**六个属性字段一个都没写**：本地仓库里只有 `"Auto"` 这一个有据可依的取值，其余合法取值（如性别/年龄的具体选项）定义在上游 OmniVoice 的 demo 代码里、未随仓库提供，**凭猜写值可能被服务端拒绝或静默忽略，不编造**。省略时代码自动补 `"Auto"`，音色可正常扫描、合成。
- **落位**：win-setup.ps1 自动拷到 `C:\xiaoya\voices\preset-design\`；config 里 `tts.voices_dir=C:\xiaoya\voices`、`tts.voice=preset-design`（脚本已补）。
- **selfcheck 校验点**（`tools/selfcheck.py`）：① `tts.voices_dir 已配置`；② `voices_dir 扫描出至少 1 个音色`；③ 配置的默认音色 `preset-design` 存在——三项靠这只预置音色过关。
- **想固定女声/年龄感**：首次启动后打开 `http://127.0.0.1:9877/` 的 Voice Design 页签，看下拉框里的**实际选项**，把选定值按字段名（gender/age/pitch/style/accent/dialect）回填进 design.json 即可，重启 TTS 生效。正式客户交付时用客户的克隆音色（ref_audio + omnivoice.txt 的 clone 型），预置 design 音色只作演示与兜底。

---

## 7. 首次启动 + 离线自检 + 短连点火（PLAN 步骤 8/10）

**首次约 20–50 分钟（其中模型下载 10GB 占大头）；以后每次启动约 3–5 分钟**：

1. 管理员 PowerShell 跑一键启动：
```powershell
powershell -ExecutionPolicy Bypass -File C:\deploy\start-all.ps1
```
它依次：WSL 内 `start_server.sh` 拉起 OmniVoice → 等 `http://127.0.0.1:9877/` 探活 200 → 新窗口启动桥 → 打开舞台页 `http://127.0.0.1:8795/stage`。
- **首次**会触发约 10GB 模型下载（已设 hf-mirror 镜像）：探活等待默认 300 秒可能不够，超时别慌——看 WSL 里 `tail -f ~/omnivoice-wsl/server.log`，下载/加载完成后**重跑 start-all.ps1** 即可（服务已在跑时它会直接跳过启动）。
- 探活失败时 start-all 会自动打印 server.log 最后 30 行，对照 `tools/omnivoice/README.md` 第四节报错表处理。
2. 设形象：舞台页设置里用「传图建形象」上传一张正脸照（脸 ≥500×500，JPG/PNG）并**启用**，或在资产库选已有资产。今晚的演示资产（尾号 542208）若账号里还在，可直接启用复用。
3. 离线自检（不花钱，先全绿再连线）：
```powershell
cd C:\xiaoya;.\.venv\Scripts\python.exe tools\selfcheck.py
```
重点看：config 可读、`vidu.api_key` 以 `vda_` 开头、avatar 已填（顶层 `avatar` 有值）、音色扫描 ≥1、ffmpeg 解码通过、OmniVoice 探活 200。
4. 短连点火：舞台页点「开始连线」，手机开秒表；画面出来后在底部输入框喂 2–3 句产品问题，验：**出声、口型对得上、回答合人设口径、统计面板 Token/积分在涨**。**3 分钟达成即断开，硬上限 5 分钟**（1 积分/秒，纪律见 RUNBOOK §5）。断开后去 Vidu 控制台对余额：官方实扣 ≈ 舞台秒数 + 约 6 秒零头（今晚实测口径）。

---

## 8. 弹幕采集器部署（PLAN 步骤 9）

**约 20–30 分钟**。代码已审计（`~/workspace/danmaku-collector/AUDIT.md`：本仓库干净、与桥零代码对接；风险集中在闭源上游 exe 与非官方采集的账号风险，须先测试号验证、客户合同披露）。

1. 装依赖（管理员 PowerShell）：
```powershell
py -3.12 -m pip install -i https://pypi.tuna.tsinghua.edu.cn/simple requests websockets
```
2. 放 `douyinLive.exe`：**只从上游官方仓库 `jwwsjlm/douyinLive` 的 release 页下载**（不要用任何网盘/群文件转手的），核对发布页信息后放进 `C:\danmaku\bin\`。未签名程序会被 SmartScreen/杀软拦截，在云机上手动放行。
3. 改主配置：`C:\danmaku\config.example.json` 复制为 `config.json`，改三处：
- `douyin.room_id` = 演示直播间房间号
- `bilibili.enabled` = **false**、`wechat.enabled` = **false**（模板默认都是 true，不关会空转报错）
- 核对 `tts.output` 已是 `"dh"`、`tts.dh_url` 已是 `"http://127.0.0.1:8795"`（模板即此值，不用改）
4. 填抖音 Cookie：`bin\config.example.yaml` 复制为 `bin\config.yaml`，把本人抖音登录 Cookie 填入 `cookie.douyin`（或按上游说明用 `use_stored: true` 复用 douyinLive 自身登录态）。**Cookie 只在云机本地编辑，绝不经聊天传递。** Cookie 会过期，失效表现是采集连不上/房间状态异常，届时重取。
5. 验证采集（桥要先在跑）：
- 先只看采集：`cd C:\danmaku; python reader.py --print-only`（目标房间须正在直播；可用自家测试间或任一公开直播间房号）
- 再正式接桥：`python reader.py`，在直播间发一条弹幕 → 桥日志与舞台页应有记录（对应验收 A1 前半）
- 已知毛病：直播中长时间零事件时采集端有 180 秒静默自动重启兜底，重启期间弹幕会丢，属已知行为。

---

## 9. 直播伴侣接推流（PLAN 步骤 14 短场联调）

**约 20 分钟（含开测试播约 10 分钟）**：

1. 在云机装**抖音直播伴侣**（抖音官方渠道下载），登录演示用抖音号（须已实名；开播权限/粉丝门槛以直播伴侣内当时提示为准）。
2. 在直播伴侣里添加素材：**窗口捕获**选中舞台页所在的浏览器窗口（比浏览器源更稳）；画面应为舞台页的 RTC 数字人画面。
3. 合规件先行：直播间标题/简介注明「AI 数字人演示」，画面全程开启 **AI 生成标识**（《人工智能生成合成内容标识办法》与直播电商新规要求，客户场次默认开启、不得关闭）。
4. 点开播，用手机端抖音旁观确认：画面、声音、标识都在；场控在舞台页手动喂一句话，验端到端延迟（目标 ≤8 秒，记实测值）。
5. 联调约 10 分钟即关播；记下推流方式与延迟，作步骤 15 的预演记录。

---

## 10. 全链路点火验收（PLAN 步骤 15 正式演示 30–60 分钟）

****

开播前逐项打勾（缺一不开）：

- [] OmniVoice 探活 200、显存占用正常（3090 约 11GB，有余量）
- [] `tools/selfcheck.py` 全绿
- [] 桥、采集器、直播伴侣三件都在跑；弹幕测试条已进桥
- [] Vidu 余额 >45（开场下限）且够本场预算；DeepSeek 余额够
- [] 人设里产品信息已换成**真实产品**（不再是占位符——今晚她拒答就是因为没填）
- [] AI 标识开启、标题已注明 AI 数字人
- [] 手机秒表 + 录屏就位

演示中按 PLAN 验收清单执行（A1–A10）：弹幕端到端延迟、5 条产品问题答对、3 条资料外问题不编造、广告法/注入弹幕拦截、口播循环 ≥3 轮且段间放行答疑、场控打断+手动喂话各 1 次、手机端呈现与标识、全场稳定性。

收尾对账（PLAN 步骤 16）：断开后查 Vidu 会话 `billed_seconds` 与控制台余额、DeepSeek 用量页 token，与中间层台账（`~/workspace/middleware/`，客户 A/B 配置与月结导出已交付）三方核对，误差 <2% 为过。

---

## 11. 关机与计费注意事项

- **云主机**：按小时计费的机型，不用时**及时关机/释放**，别空烧；关机是否停计费、释放后磁盘是否保留，以晨涧云控制台当时规则为准——**租机时就看清并记下**（第 1 步）。长期用再比包月价。
- **Vidu**：连线即按秒计费（1 积分/秒）；任何联调先想好测什么、测完立即断开；余额 <45 积分开不了场，充值留余量；每场必查 billed_seconds 入台账。
- **DeepSeek**：按 token 计费，一场演示 <2 元量级，20 元充值够整个演示期。
- **退租/换机前的清场**（云机上存过真 Key 与抖音 Cookie，按此删干净）：
- 停服务：舞台页断开 → 关桥窗口 → WSL 里 `pkill -f demo_flashinfer.py`
- 删文件：`C:\xiaoya\key.txt`、`C:\xiaoya\config.json`、**`C:\xiaoya\config.json.bak`**（桥每次保存配置会自动把上一版备份成.bak，只删 config.json 等于没删干净——`src/config.py` 实锤）、`C:\danmaku\config.json`、`C:\danmaku\bin\config.yaml`
- 退账号：Vidu、DeepSeek、抖音（直播伴侣与网页版）逐个退出登录，不要只关窗口
- 若整机释放/销毁，确认云盘一并删除

---

## 12. 避坑清单（网咖实测 + 仓库文档汇总）

1. **torch 必须 cu130**：`uv pip install torch --index-url https://download.pytorch.org/whl/cu130`。用 cu129 会报 `requires GPUs with sm75`——这是 OmniVoice 安装最常见的失败原因（wsl-setup.sh 已写死 cu130）。
2. **模型下载走国内镜像**：`HF_ENDPOINT=https://hf-mirror.com`（脚本已设并写入.bashrc）。不设镜像时 10GB 模型可能长时间卡在下载。
3. **形象别只填 `vidu.avatar_id`**：那个字段全仓库没人读。引擎只认顶层 `avatar`（舞台页「传图建形象/启用资产」会写进去）；自检报「未配置形象」先去舞台页设，不要改模板字段。
4. **`config.json.bak` 漏删**：见 §11 清场——config.json 与.bak、key.txt 三个一起删。
5. **.sh 文件的 CRLF**：从 Windows 拷进 WSL 的脚本先 `sed -i 's/\r$//'`，否则报 `/usr/bin/env: 'bash\r': No such file`。wsl-setup.sh 对 start_server.sh 已自动处理；start_server.sh 本体若被 Windows 编辑过同理。
6. **9877 被占**：`Address already in use` = 已有 OmniVoice 实例在跑（start_server.sh 自带检测会直接跳过）；要重启先 `pkill -f demo_flashinfer.py`。
7. **WSL 里先验 GPU**：进 Ubuntu 跑不出 `nvidia-smi` 就别往下装——先查 Windows 驱动与发行版是不是 WSL2（`wsl -l -v` 的 VERSION 列）。
8. **`omnivoice_base` 地址**：桥优先探 `127.0.0.1:9877`，一般不用改；若舞台页报 TTS 不可达，再把 config 的 `tts.omnivoice_base` 改成 `wsl hostname -I` 查到的 WSL 内网 IP——注意该 IP 每次 WSL 重启会变，改完下次开机可能要再改。
9. **douyinLive.exe 来源**：只认上游 `jwwsjlm/douyinLive` 官方 release；它是闭源未签名二进制，本次审计范围之外——先用测试号跑、观察无异常再上正式号；杀软拦截在云机本地放行，不要为它关掉整个杀软。
10. **抖音 Cookie 纪律**：只存云机本地 `bin/config.yaml`，不进 Git、不经聊天/网盘；过期就重取，别把「采集连不上」误判成桥坏了。
11. **预检只用 v2**：v1 解析 wsl 输出会乱码误报「已装 Ubuntu」（2026-11-30 网咖实测翻车）；v2 改走注册表 Lxss 判定 + UTF-16 正确解码。
12. **网咖式管控坑不要怕**：商店通道被拦、防火墙服务被锁是网咖机特有管控，云主机正常环境不会有；真遇 `wsl --install` 失败，用 §3 的 rootfs `--import` 旁路。
13. **脚本编码**：本包.ps1 为纯 ASCII 或带 BOM 的 UTF-8，在中文 Windows + PowerShell 5.1 下可直接跑；采集器的.cmd 是 GBK 编码，非中文区域设置下乱码只是显示问题、不影响运行。
14. **连线纪律**：点「开始连线」那一秒就开始扣费，画面出来前的等待也在扣；联调 3–5 分钟、演示按预算时长，结束人工确认断开并核对 billed_seconds——不要在连着的状态里慢慢改配置调试。
15. **发行版名字**：`wsl --install -d Ubuntu-22.04` 装出的发行版就叫 `Ubuntu-22.04`；start-all.ps1 自动从注册表找 Ubuntu 开头的发行版，找不到时用 `-Distro Ubuntu-22.04` 显式指定。

---

## 附：部署当天总耗时估算

| 阶段 | 耗时 |
|---|---|
| 验机（§1） | ~10 分钟 |
| 拷文件（§2） | ~5–10 分钟 |
| WSL 安装+重启+验证（§3） | ~15–25 分钟 |
| wsl-setup.sh（§4） | ~15–30 分钟 |
| win-setup.ps1 + 填两把 Key（§5） | ~10–15 分钟 |
| 首次启动（含 10GB 模型下载）+ 自检 + 短连点火（§7） | ~25–55 分钟 |
| 采集器部署与验证（§8） | ~20–30 分钟 |
| 直播伴侣联调（§9） | ~20 分钟 |
| **小计（部署+联调，不含正式演示）** | **约 2–3.5 小时** |
| 正式演示一场（§10，30–60 分钟）+ 对账复盘 | 约 1–1.5 小时 |
| **部署当天合计** | **约 3–5 小时** |

> 模型与 torch 等大下载若已在验机那 1 小时内跑完，后续按小时计费的占用主要就是联调与演示本身。
