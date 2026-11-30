# 网咖电脑快速试跑包 · RUNBOOK

- 制定日期：2026-11-30
- 场景：网咖 RTX 4070（12GB 显存）Windows 电脑，**单次会话、先跑一下的冒烟测试**，不是长期部署。
- 目标链路：部署小雅卖货版 → 舞台页手动喂话 → DeepSeek 回答 → OmniVoice 出声 → 短连 Vidu 3–5 分钟出画 → 立即断开。
- 资源上限：Vidu 免费 **1,000 积分**（1 积分/秒 ≈ 16 分钟连线额度，余额 <45 积分开不了场）；DeepSeek 余额 20 元（本次消耗可忽略）。
- 依据：`~/workspace/demo-room/PLAN.md` 步骤 7/8/10；小雅 README §2–§4；`tools/omnivoice/README.md`。
- 本包文件：`RUNBOOK.md`（本文件）、`precheck.ps1`（只读预检脚本）。

> ### 2026-11-30 19:01 修订（对照现场实际执行）
> - **形象路线已改**：现场决定不预先克隆形象，改走传图（`image_uri`），P1、§1.1 终止条件③、§3 第 6 步、§4 已按此改过。旧版“没有 avatar_id 就取消试跑”作废。
> - **时间预算注意**：本次现场没有按 §2 提前备好外带包（OmniVoice 模型 ~10GB、wheelhouse 均未预下载），`start_server.sh` 在无本地模型时会**自动从 HuggingFace 下载约 10GB**（`tools/omnivoice/README.md:37`），这正是 §8 里“什么都没预下、全靠网咖现场下载”那一行（2.5–3.5 小时，不建议）。动手拉模型前先看网速/掐时间：若下载太慢，改走 §1.1 L1 无声彩排（桥 + 舞台页 + DeepSeek 文字 + Vidu 画面，不拉 10GB 模型），先把链路和积分账验了，语音引擎留到云主机再装。

---

## 0. 出发前必须备齐（在网咖之外完成，现场不临时抱佛脚）

| # | 事项 | 说明 |
|---|---|---|
| P1 | 形象二选一：avatar_id **或**一张照片（image_uri） | 试跑不用预先克隆形象：组件版开会话时 `avatar_id` 与 `image_uri` 二选一，`image_uri` 优先（代码依据：`src/engine.py:261-270` 会话体只读顶层 `avatar.image_uri` / `avatar.avatar_id`，两者皆无会报“未配置形象”；`tools/selfcheck.py:54-55` 自检项原文就是“avatar 有 avatar_id 或 image_uri”；`src/vidu/client.py:97` 有图片三步上传）。现场在舞台页用 `/api/avatars/use` 传一张照片即可出画。正式克隆（1 张照片，脸 ≥500×500）留到给客户交付时再做。两者皆无才取消试跑。⚠️ 注意：配置模板里的 `vidu.avatar_id` 字段**代码里没人读**，只填它等于没配形象——形象必须走舞台页设置（见 §4）。 |
| P2 | 两把 Key 在手边 | Vidu API Key（`vda_...`）与 DeepSeek API Key 只记在用户本人手机备忘录里，**不预先写进任何要拷进网咖的文件**，到现场再填、走时删除（见 §6） |
| P3 | 外带包已打包 | 按 §2 清单准备一个 ≥32GB 的 USB 3.0 移动硬盘/U 盘，总量约 18–22GB（大头是模型与 torch wheels） |
| P4 | 演示问句已想好 | 舞台页手动喂的话术 2–3 句（如产品价格/发货问题），用卖货人设里已填的口径；本次**不装弹幕采集器**（PLAN 步骤 9 不在试跑范围），只验证手动喂话链路 |
| P5 | 计时工具 | 手机开秒表，连线前启动（见 §5 积分纪律） |

---

## 1. 现场第一步：环境预检（约 5 分钟，先于一切安装）

把外带包里的 `precheck.ps1` 拷到桌面，右键用 PowerShell 运行；若被执行策略拦截：

```powershell
powershell -ExecutionPolicy Bypass -File .\precheck.ps1
```

脚本只做只读检查，依次输出：Windows 版本、管理员权限、WSL 状态、Python 版本、ffmpeg、显卡与显存、磁盘剩余空间，最后一句给结论。逐项人工核对表：

| 检查项 | 命令（脚本已含） | 通过标准 | 不通过时应对 |
|---|---|---|---|
| 管理员权限 | 脚本内 WindowsPrincipal 判断 | 是管理员 | **关键分叉**：无管理员 → 不能装 WSL2/Python 系统级组件。WSL2 已启用则可继续（用户级安装 uv/venv）；WSL2 未启用 → 直接跳 §1.1 降级判断，不要硬试 |
| WSL2 是否启用 | `wsl --status`、`wsl -l -v` | 有 Ubuntu 发行版且版本为 2 | 未装任何发行版：管理员 PowerShell 执行 `wsl --install -d Ubuntu-22.04` 后**必须重启**。重启前先确认本机有没有「重启还原」（问网管/看开机画面提示）：**若重启即还原，WSL 安装在重启后会被抹掉，这条路在本机走不通** → 跳 §1.1 |
| Python | `python --version` / `py -3.12 --version` | 3.12.x | 用外带包装：`python-3.12.x-amd64.exe`（约 25MB），勾选 Add to PATH；无管理员时选「仅当前用户」安装 |
| ffmpeg | `ffmpeg -version` | 有版本号输出 | 用外带包的 ffmpeg 静态版 zip（约 80MB）解压到仓库旁目录，把其 `bin` 临时加入 PATH（`$env:Path = "<解压路径>\bin;$env:Path"`，仅当前窗口有效，正合网咖场景） |
| 显卡/显存 | `nvidia-smi` | RTX 4070、总显存 ≈12GB（12282MiB） | 显存 <8GB → OmniVoice 起不来，走 §1.1 无声降级；nvidia-smi 不存在 → 驱动异常，本机放弃，换机器 |
| 磁盘空间 | 脚本输出 C 盘（及外带包所在盘）剩余 | 本机盘 ≥25GB 可用（WSL 发行版 + 环境 + 模型缓存要落本机盘） | 空间不足：模型与仓库放移动硬盘，WSL 发行版可用 `wsl --import` 指定到移动硬盘路径；仍不足 → 换机器 |
| 显存占用 | `nvidia-smi` 进程列表 | 没有游戏/其他 AI 程序占大显存 | 网咖机器常预开游戏加速器/游戏本体，先关掉；OmniVoice 实测要吃约 11GB，4070 的 12GB 只够它一个大户 |

### 1.1 降级与终止判断（按顺序往下退，每退一级都仍有收获）

| 级别 | 触发条件 | 本次还做什么 | 放弃什么 |
|---|---|---|---|
| L0 完整试跑 | 预检全过 | §3–§5 全流程：出声 + 连 Vidu 出画 | — |
| L1 无声彩排 | 无管理员且 WSL2 未启用 / 显存不足 / WSL 装到一半失败 | 桥 + 舞台页照常部署（§3 跳过 WSL 部分）：舞台页能开、手动打字走 DeepSeek 出文字与字幕、可短连 Vidu 看画面动（README「方案 B」：没 TTS 她不会说话） | 出声；连 Vidu 只验画面与计费，压到 2–3 分钟 |
| L2 纯离线验证 | 连桥都装不动（网络全断且外带包缺件） | 跑 `tools/selfcheck.py` 中不依赖部署的部分无望时，至少在外带包里对照 RUNBOOK §7 清单复核文件完整性，记录缺项 | 本次试跑整体顺延 |
| **终止** | ①无管理员 + WSL2 未启用 + 机器重启还原（三者中前两项成立且急需重启装 WSL）；②nvidia-smi 不可用；③既没有 avatar_id、也没有可传的图片（image_uri 二选一，见 P1） | 收拾东西走人，按 §6 清理已留痕迹；结论记为「网咖机不具备试跑条件，改云主机」，不要在网咖硬耗一下午 | 全部 |

---

## 2. 外带包清单（按下载量从大到小，全部提前下好）

> 原则：**能在别处下的，绝不在网咖下**。网咖网络质量不可控，现场只允许 ≤100MB 级别的小额补下载（走清华镜像）。

| 件 | 大小（约） | 提前准备方法 | 现场用途 |
|---|---|---|---|
| OmniVoice 模型快照 `OmniVoice-bf16/` | **~10GB** | 在别的机器上 `export HF_ENDPOINT=https://hf-mirror.com` 后从 HuggingFace 拉 `k2-fsa/OmniVoice` 完整快照，整个文件夹拷入外带包 | 启动时以参数指定本地路径，跳过现场下载（现场下 10GB 是本次最大耗时黑洞） |
| WSL 侧 wheelhouse（torch cu130 + flashinfer + OmniVoice requirements） | **~6–9GB** | **必须在一台 Linux/WSL 机器上**执行 `pip download`/`uv pip download` 按 manylinux 平台拉取（在 Windows 上下会拿到错平台的包）；torch 务必 cu130 索引（`https://download.pytorch.org/whl/cu130`），cu129 会报 `requires GPUs with sm75` | WSL 里离线建 venv：`uv pip install --no-index --find-links <wheelhouse> ...` |
| Ubuntu-22.04 rootfs tar（可选） | ~1GB | 微软官方 Ubuntu 22.04 rootfs/appx 解包取 `install.tar.gz` | `wsl --install` 走不通或太慢时用 `wsl --import Ubuntu-22.04 <落盘路径> <tar>` 导入（仍需 WSL 功能已启用 + 管理员） |
| Windows 侧 wheelhouse（桥的 requirements.txt） | ~200–400MB | 任意机器 `pip download -r requirements.txt -d wheelhouse-win`（fastapi/uvicorn/httpx/websockets/numpy/gradio_client 等） | 桥离线装依赖：`uv pip install --no-index --find-links <wheelhouse-win> -r requirements.txt` |
| ffmpeg 静态版 zip | ~80MB | 常用静态构建（如 gyan.dev essentials）下载 zip | 解压即用，临时加 PATH（见 §1） |
| Python 3.12 安装包 | ~25MB | python.org 官方 `python-3.12.x-amd64.exe` | 现场装 Python 本体 |
| uv 安装包 | ~15MB | GitHub astral-sh/uv 的 `uv-x86_64-pc-windows-msvc.zip` | 解压出 `uv.exe` 直接用，免装 |
| 小雅仓库 + 卖货改造稿 | ~11MB | 见 §7 文件清单 | 部署主体 |
| 预置音色文件夹 | <1MB | 备一个 **design 型音色**（子文件夹内只有 `design.json`，按属性设计音色、无需参考音频），免去现场录克隆样本 | 放进 `tts.voices_dir`，selfcheck 的音色项靠它过关 |

**打包校验**：出发前在另一台电脑上把外带包目录树列一遍，逐项对 §7 清单打勾；模型文件夹抽查包含 safetensors/config 文件且大小在 GB 级（防止拉到一半的残包）。

---

## 3. 现场安装（预检 L0 路线，按耗时排序执行）

> 顺序刻意按「先大件、后小件」排：大件在拷贝/解压时，人可以并行做配置（§4）。

**第 1 步 · 落盘仓库与模型（拷贝约 11GB，USB 3.0 约 5–15 分钟）**
- 把仓库拷到本机盘（如 `C:\xiaoya-run\`，**不要直接在 U 盘上跑**，WSL 与 venv 对慢速盘很敏感）；模型文件夹拷到本机盘任意位置，记住路径（第 4 步要用）。

**第 2 步 · WSL2 与 Ubuntu（已启用则跳过；新装约 10–20 分钟 + 重启一次）**
- 管理员 PowerShell：`wsl --install -d Ubuntu-22.04`，重启后进 Ubuntu 设用户名/密码（**密码当场记在手机里，走时这台机器的数据按 §6 处理**）。
- 或用 rootfs 导入：`wsl --import Ubuntu-22.04 C:\xiaoya-run\wsl <外带包>\install.tar.gz`。
- 进 Ubuntu 后确认 GPU 直通：`nvidia-smi` 在 WSL 里也能看到 4070 才算通。

**第 3 步 · Windows 侧桥环境（约 5–10 分钟）**
```powershell
# Python（若预检已装则跳过）：运行外带包 python-3.12.x-amd64.exe，勾 Add to PATH
# uv：把外带包 uv.exe 放进仓库目录即可直接 .\uv.exe 调用
cd C:\xiaoya-run
.\uv.exe venv .venv --python 3.12
.\uv.exe pip install -r requirements.txt --no-index --find-links <外带包>\wheelhouse-win
# 若 wheelhouse 缺件，再走镜像补下（小额）：
# .\uv.exe pip install -r requirements.txt --default-index https://pypi.tuna.tsinghua.edu.cn/simple
ffmpeg -version   # 按 §1 方式确认可用
```

**第 4 步 · WSL 侧 OmniVoice 环境（离线装约 10–20 分钟）**
```bash
# 以下在 Ubuntu-22.04 里执行
sudo apt update && sudo apt install -y ffmpeg git        # apt 若慢/失败，先跳过：WSL 里 ffmpeg 缺失会影响个别功能，TTS 主链路先验证
git clone https://github.com/k2-fsa/OmniVoice ~/omnivoice-wsl   # 仓库很小；无网时把外带包里预 clone 的副本拷进来
cd ~/omnivoice-wsl
uv venv .venv --python 3.12 && source .venv/bin/activate        # uv 没有就先 curl -LsSf https://astral.sh/uv/install.sh | sh
uv pip install --no-index --find-links /mnt/<盘>/<外带包>/wheelhouse-wsl torch flashinfer-python flashinfer-jit-cache
uv pip install --no-index --find-links /mnt/<盘>/<外带包>/wheelhouse-wsl -r requirements.txt
# 把本仓库的服务脚本拷进来（关键，缺它起不来）：
cp /mnt/c/xiaoya-run/tools/omnivoice/{demo_flashinfer.py,start_server.sh} ~/omnivoice-wsl/
chmod +x ~/omnivoice-wsl/start_server.sh
```

**第 5 步 · 启动 OmniVoice 并验活（约 3–5 分钟，含模型加载预热）**
```bash
bash ~/omnivoice-wsl/start_server.sh /mnt/c/<模型落盘路径>/OmniVoice-bf16
# 等 1~3 分钟后：
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:9877/    # 期望 200
nvidia-smi   # 确认显存占用约 11GB（在 Windows 侧看也行）
```
- 200 不出来就看 `tail -30 ~/omnivoice-wsl/server.log`，对照 `tools/omnivoice/README.md` 的报错表修，不要盲目重启重装。

**第 6 步 · 离线自检（约 2 分钟，不花钱）**
```powershell
cd C:\xiaoya-run
.venv\Scripts\python.exe tools\selfcheck.py
```
- 重点看四项：config 可读、`vidu.api_key` 以 `vda_` 开头、**avatar 已填（顶层 `avatar` 字段里 `avatar_id` 或 `image_uri` 任一即可；模板里的 `vidu.avatar_id` 不算，自检不认它）**、音色扫描 ≥1 个、ffmpeg 解码项通过。有红叉先修再连线——**自检不过，绝不点连线烧积分**。若自检报“未配置形象”，先去舞台页用 `/api/avatars/use` 传图/选形象，不要只改 `vidu.avatar_id`。

---

## 4. 写配置（与第 1 步拷贝并行做，字段只填这几处）

由 `config.example.json` 复制出 `config.json`（卖货版模板已含卖货人设与拦截词，不要用原版娱乐配置）。只动以下字段，其余保持模板原值：

| 字段 | 填什么（占位符示意） | 备注 |
|---|---|---|
| `vidu.api_key` | `vda_<现场从手机抄入>` | 现场手输/粘贴，**不预先写进外带包文件** |
| `vidu.avatar_id` | **不要只填这里——代码不读它** | ⚠️ 引擎只读顶层 `avatar` 字段（`src/engine.py:261-268`），模板里的 `vidu.avatar_id` 全仓库无人读取。试跑走传图：在舞台页用 `/api/avatars/use` 传一张照片，它会把 `{"avatar": {"image_uri": ...}}` 写进 config（`src/bridge.py:1403-1417`，与 avatar_id 互斥、image_uri 优先）。正式克隆的形象 ID 也经由舞台页设置，不要手填 `vidu.avatar_id`。自检通过的标志是顶层 `avatar` 有值，不是 `vidu.avatar_id` 有值。 |
| `action.library_id` | `"0"` | 不建动作库就用平台默认，保持模板值 |
| `llm.key_file` | `key.txt` | 仓库根目录建 `key.txt`，内容只有一行 DeepSeek API Key（现场建，见 §6 删除） |
| `llm.provider` / `llm.model` / `llm.base_url` | `deepseek` / `deepseek-flash` / `https://api.deepseek.com` | 模板默认值，不动 |
| `llm.persona` | `xiaoya` | 指向 `personas/xiaoya.json` 卖货人设，不动 |
| `tts.omnivoice_base` | `http://127.0.0.1:9877` | 代码默认会先探 127.0.0.1；若模板里该字段是旧内网 IP，必须改掉，连不上时改填 `wsl hostname -I` 的地址 |
| `tts.voices_dir` | `<预置音色文件夹所在目录>` | 指到外带包预置音色的父目录（可直接放仓库内，如 `C:\xiaoya-run\voices`） |
| `tts.voice` | `<预置音色名>` | 与 voices_dir 下子文件夹同名；selfcheck 会校验它存在 |
| `bridge.port` | `8795` | 不动 |

填完先跑 §3 第 6 步自检，再往下走。

---

## 5. 试跑与积分纪律（1,000 积分 = 约 16 分钟总连线额度）

### 5.1 连线前确认清单（逐项打勾，缺一不连）

- [ ] OmniVoice 探活返回 200，显存占用正常
- [ ] `tools/selfcheck.py` 全绿（或仅剩与本次无关的提示项）
- [ ] 桥已启动：`.venv\Scripts\python.exe -m src.main` 无报错，浏览器打开 `http://127.0.0.1:8795/stage` 舞台页正常
- [ ] Vidu 控制台余额 ≥ 300 积分（本次预算上限）且 >45（开场下限）
- [ ] 手机秒表就位；喂话的 2–3 句问题已打开备忘
- [ ] 心里有数：**点「开始连线」的那一秒就开始按秒扣费**，画面出来前的 5–15 秒连接等待也在扣

### 5.2 连线执行（硬上限 5 分钟，建议 3 分钟达成即断）

1. 舞台页点「开始连线」，同时启动秒表。
2. 画面出来后（约 5–15 秒），在底部输入框依次喂预备的 2–3 句卖货问题，每句等她说完再喂下一句。
3. 观察三件事并记下：①回答内容对不对产品口径；②口型与声音是否对得上、延迟 roughly 几秒；③舞台页统计面板的 Token 与积分数字在涨。
4. **到 3 分钟：目标动作已完成就立即断开；最迟 5 分钟无条件点「断开」**，不管还想多看什么——剩下的额度是留给失败重试的，不是留给欣赏的。
5. 断开后立刻去 Vidu 控制台对余额：本次实际消耗 = 连线前余额 − 连线后余额，与秒表时长（×1 积分/秒）应基本吻合，记下这组数字（这是 PLAN 步骤 16 对账的第一次实测数据）。

### 5.3 失败重试纪律

- 第一次连线失败（401/连不上/无画面）：**先断开、先查日志与配置，再重试**；禁止在连着的状态里现场改配置慢慢调——连着的每一秒都在扣费。
- 总连线时长（含失败次）控制在 **10 分钟以内**，给 1,000 积分留至少 1/3 余量；两次失败即停，按 §1.1 降级或终止，不要把免费额度一次烧光。

---

## 6. 收尾清单（网咖安全，离开前逐项做完，约 10 分钟）

**停服务**
- [ ] 舞台页已点「断开」，Vidu 控制台余额不再变化（隔 1 分钟刷新确认）
- [ ] 关掉桥的命令行窗口；WSL 里 `pkill -f demo_flashinfer.py` 停掉 OmniVoice

**删敏感文件（本机盘 + 仓库目录）**
- [ ] 删除 `C:\xiaoya-run\key.txt`
- [ ] 删除 `C:\xiaoya-run\config.json` 及其自动备份 `config.json.bak`（save_conf 会留上一版，**两个都要删**）
- [ ] 若音色用了本人录音克隆素材，删除对应 voices 文件夹；design 型预置音色可留（无个人数据）
- [ ] 删除 WSL 里可能落盘的敏感物；若 Ubuntu 是本次新建且存过任何账号/Cookie，执行 `wsl --unregister Ubuntu-22.04` 整盘注销（环境反正带不走）

**退账号（浏览器逐个点退出登录，不要只关标签页）**
- [ ] platform.vidu.cn 退出登录
- [ ] DeepSeek 开放平台退出登录
- [ ] 抖音（如有登录）退出登录
- [ ] 浏览器清除本站点 Cookie/历史（或直接用无痕窗口完成全程——**更推荐：下次从一开始就用无痕模式**）

**总清理**
- [ ] 删除桌面上的 `precheck.ps1` 副本与解压残留；清空回收站
- [ ] 若本机有重启还原：关机/重启一次让系统自动还原，是最彻底的清场（前提是试跑记录已记在手机里）
- [ ] 带走外带包介质，检查 U 盘/移动硬盘没有落下

---

## 7. 试跑文件清单（拷什么、从哪拷）

### 7.1 从 `~/workspace/xiaoya-source/` 拷（部署主体，整仓约 11MB）

整仓拷入外带包，改名/保持原名均可（现场落盘为 `C:\xiaoya-run\`）。关键构成核对：

| 内容 | 路径 | 用途 |
|---|---|---|
| 桥与引擎源码 | `src/`（bridge.py / engine.py / llm.py / dm_router.py / koubo.py / tts/ / vidu/） | 主程序 |
| 舞台页 | `stage/index.html` | 手动喂话操作台 |
| 卖货配置模板 | `config.example.json` | 复制成 config.json 的母版（与 xiaoya-douyin 版一致，已核对相同） |
| 卖货人设 | `personas/xiaoya.json` | llm.persona 指向它 |
| 依赖清单 | `requirements.txt` | 生成 wheelhouse 与现场装依赖 |
| OmniVoice 服务脚本 | `tools/omnivoice/demo_flashinfer.py`、`tools/omnivoice/start_server.sh` | 拷进 WSL 的 `~/omnivoice-wsl/`（关键易漏项） |
| 离线自检 | `tools/selfcheck.py` | §3 第 6 步 |
| 启动脚本 | `启动-组件版全链路.cmd`、`start-component-stack.ps1` | 可选：一键拉起桥+TTS+舞台页（缺件自动跳过） |
| 产品模板 | `product-template.json` | 演示产品口径来源（已揉进人设时可只作对照） |

注：`assets/` 演示素材（约 5MB）与本次试跑无关，但整仓拷贝省事，不必剔除。

### 7.2 从 `~/workspace/xiaoya-douyin/` 拷（改造稿母本，小文件）

| 内容 | 路径 | 用途 |
|---|---|---|
| 口播话术 | `KOUBO-卖货话术.md` | 喂话句与口播段的参考稿 |
| 产品模板 | `product-template.json` | 与 7.1 同名文件互为备份 |
| 人设母本 | `personas/xiaoya.json` | 与仓库内人设互为备份（改人设时改母本再同步） |
| 改造说明 | `CHANGES.md`、`AUDIT.md` | 现场若对配置有疑问时查依据，不参与运行 |

`raw/` 子目录是改造过程底稿，**不用拷**。

### 7.3 现场新建（不从任何地方拷）

| 文件 | 内容 | 生命周期 |
|---|---|---|
| `config.json` | 按 §4 填占位符对应的真实值 | 用完按 §6 删除（含 .bak） |
| `key.txt` | 一行 DeepSeek API Key | 用完按 §6 删除 |

---

## 8. 现场耗时粗估（供排时间）

| 情形 | 预检 | 安装部署 | 试跑+收尾 | 合计 |
|---|---|---|---|
| 外带包齐全 + WSL2 已启用 | ~5 分钟 | ~30–45 分钟 | ~20 分钟 | **约 1–1.5 小时** |
| 外带包齐全 + WSL2 需新装（可重启、非还原机） | ~5 分钟 | ~60–90 分钟 | ~20 分钟 | **约 1.5–2 小时** |
| 什么都没预下、全靠网咖现场下载 | ~5 分钟 | 2 小时起（10GB 模型 + 数 GB wheels 看网速） | ~20 分钟 | **2.5–3.5 小时，不建议** |
| 触发终止判断（无管理员/还原机/无 avatar） | ~5 分钟出结论 | — | 清理 ~10 分钟 | 约 15 分钟止损 |

---

## 附：与 PLAN.md 的对应关系

- 本手册 = PLAN 步骤 7（部署）+ 步骤 8（配置点火）+ 步骤 10（短连自检）的网咖压缩版；
- 砍掉的部分：步骤 9 弹幕采集器（本次手动喂话代替）、步骤 11–13 中间层、步骤 14–16 推流与正式演示——均等长期部署环境（云主机/自有机器）再做；
- 本次试跑的实测数据（连线秒数 vs 积分消耗、端到端延迟、回答口径）要记回手机备忘录，作为 PLAN 步骤 16 复盘的第一份实测输入。
