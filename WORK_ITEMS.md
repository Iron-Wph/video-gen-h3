# MiniMax H3 单镜头工作项

> 设计基线：`DESIGN.md` v0.4（已批准，2026-08-21）。远程 Issue 系统未配置，因此本文档是当前任务与证据的事实源。设计批准只放行代码实现，不授权任何付费 H3 请求。

## WI-014 — 《影子》缺失模式真实冒烟测试

- 状态：已完成；`text_to_video` 与“图片＋视频＋音频” `reference_to_video` 真实冒烟测试均已通过。
- 目标：用统一的 5 秒无脸、固定机位《影子》镜头，完成尚缺真实付费证据的 `text_to_video` 与“图片＋视频＋音频” `reference_to_video` 模式。
- 关联设计：`REQ-MEDIA-001`–`REQ-MEDIA-004`；`REQ-COST-001/002`；`API-MEDIA-001`。
- 当前输出：`projects/shadow-smoke/director-plan.md`；`script-t2v.yaml`；`script-r2v.yaml`；一张 1344×768 PNG；一段 2 秒 24fps H.264 MP4；一段 2 秒 48kHz WAV；可复现素材生成脚本。
- 阶段闸门：先通过 schema、媒体、fake render 和真实节点无网络载荷验证；用户确认构图图当前哈希后，两个 5 秒视频各自单独费用批准，不自动重试或推进。
- 当前素材哈希：构图图 `925fe6d3fc5e1925f63c5156490af4e54c760cfe9f3c3fb43b9ea435ed9b43b6`；运动视频 `95969f4bb4e4ecc008a32fdfae9d8fb4ff6e1883fd5306ee14db7a1255f8c54e`；节拍音频 `2a140defc9b80fab9b00074b69faa4cb22a40188fdd7aa050cbb266ab20cd620`。
- 素材批准：用户于 2026-08-27 明确回复“批准”，已在 `projects/shadow-smoke/approvals.jsonl` 记录 `shadow-composition-v01` 与完整 SHA-256；该批准不授权付费视频提交。
- 预检证据：两份 schema 校验通过；媒体为 2.000s/24fps H.264 与 2.000s/48kHz WAV；fake render 各成功一次；ComfyUI 探针的全部三模式节点和媒体加载节点均可用；真实节点载荷截取证明 `reference_video`/`reference_audio` 角色，`network_requests=0`；混合参考 staging 回归增加后完整套件 `84 passed in 5.74s`，Ruff 和 `git diff --check` 通过。
- 真实 T2V 证据：用户于 2026-08-27 批准后只提交一次；run `859140d9-cd31-4094-96fb-0a3bf5d2fbb2`，prompt `271bcebc-6918-433f-bcff-fb060198e2fd`，MiniMax task `2092940391995293696`。轮询阶段遇到一次 TLS 连接重置，本地 run 标记失败；只查询原 task ID 后确认远端 `succeeded`并下载既有结果，未新建任务。产物 1344×768/24fps/5.175s/H.264+AAC，SHA-256 `355d7215362481db72860a4ba2472bae77fff5a5d318e5a0a34f1a0c267bc815`；抽帧 QC 通过，仅有前约 1 秒入画稍晚。
- 真实 R2V 证据：用户分别批准构图图和费用后，首次本地执行在 staging 阶段退出，`prompt_id=null`且 H3 创建请求 0。修复“图片上传先创建目录”的真实副作后，只提交一次远端任务；run `6188c623-01ae-4487-b743-5b947a7faeb5`，prompt `0b7d89f5-bbf8-4109-bef2-277377f3e86f`，MiniMax task `2092945504522358784`，158.335s 成功。产物 1344×768/24fps/5.175s/H.264+AAC，SHA-256 `df15ee2a0205a649589f395847feea76526a36ae4758d682d13aa1d0d78dc5e8`。画面复现构图，运动在前 2 秒从左到中央；输出音轨三个峰值与参考一致，前 2 秒归一化相关系数 `0.982931`。
- 最终费用/网络证据：H3 创建请求 2（T2V 1，R2V 1）；ComfyUI queue 2；远端成功视频 2；自动重试 0。

## WI-013 — 《余光》15 秒多镜头实际制作

- 状态：阶段 A/B/C 已批准；`SC01_SH01c` 已在用户单镜头费用批准后成功生成并完成抽帧 QC，与现有 SH02 的 10 秒本地硬切预览已生成；等待用户观看确认，SH03 仍未获费用批准。
- 目标：用一个 15 秒、3 镜头的原创科幻寓言，完整演练“Codex 剧本→角色/场景图→首尾帧→逐镜头批准→本地成片”。
- 关联设计：`REQ-PROJECT-001`–`REQ-PROJECT-004`、`REQ-COST-001/002`、`REQ-ASSEMBLY-001/002`。
- 当前输出：`projects/afterglow-garden/director-plan.md`；`asset-prompts.md`；`keyframe-prompts.md`；`video-qc.md`；`project.yaml`；已批准的 M-7/温室素材各 1 张；SH01、SH02、SH03 首尾帧各 1 组；旧 SH01、替代 SH01c、SH02 视频各一条；旧/新两版 SH01→SH02 本地硬切预览；已批准的 SH01c v06 尾帧、物化脚本、精确切点证明和三拍故事板预演。
- 阶段闸门：未批准导演方案前不生成图片；未批准图片当前哈希前不生成视频；每个镜头的费用授权独立。
- 下一证据：用户观看 `SC01_SH01c` 单镜头与新 SH01c→SH02 硬切预览，确认动作质感和跳切是否可接受；未获新的明确费用批准前不生成 SH03，也不重试 SH01c。
- 当前费用/网络证据：内建 `imagegen` 累计生成 18 张静态图（8 张当前素材/关键帧，10 张被修订稿或预演中间态取代）；H3 创建请求 3；ComfyUI queue 3；成功视频 3；自动重试 0。
- 阶段 B 候选哈希：
  - `AGLO_CHAR-m7_v02_ref-body.png`：`3af4cfde129e04d9c95bfdd0b901981c7747848e03383377049a248650a48517`
  - `AGLO_LOC-greenhouse_v01_plate-wide.png`：`8d6089c7db5e3dad23f604a08281c22362cc73ce5691d5f0325fe2d6ec97cac6`
- 阶段 B 已批准基础素材（用户于 2026-08-23 明确回复“批准”）：上述角色 v02 与场景 v01 哈希。
- 已批准关键帧哈希（用户于 2026-08-23 回复“都批准”）：
  - SH01 v03 first：`ff7abe1203a92f8b6ef586a3672a6e6a32b3e39618441b95337412db68ac1eea`
  - SH01 v03 last：`1c791b03f97b5db096edb700903ed37c0d894f6abb9103ecb925d2d01ea2b774`
  - SH02 v01 first：`5dd6b157a2cd1c7eed18214ae2f423c410973b0e92eb63c2f020b12e55e432fc`
  - SH02 v01 last：`59c1dab3ea2c00904f18601cac6bb27236f1a8f30af792539a4b8e3affce3368`
  - SH03 v02 first：`c65c181e1964583060073e280de01ba47f805791346569f3e3dd98d0daf070a1`
  - SH03 v02 last：`2e663afb6da557c391ec45db00a5e500f2981901428a3a1a54587caca6dbdde9`
- 当前替代尾帧：SH01 v06 last `1cf73b93badddfd66056b63da2ed8ef351422f0f7554e30ff689dda4a57b8fff`；用户于 2026-08-25 批准当前哈希，v04 last 的旧批准未被继承。
- SH01b v04 调整测试（2026-08-24）：4 秒/24fps/96 帧本地静态硬切证明 SHA-256 `b635c0cb59e9c2622e33d7c16b1ca504c40d9147e663bbe6e849b825af77ebed`；项目校验退出 0，状态为 `needs_keyframe_approval`；fake+confirm 退出 27 且 H3/queue/run 均为 0；完整测试 `83 passed`，Ruff、design-doc lint、`git diff --check` 全绿。
- SH01b→真实 SH02 动态预演（2026-08-24）：1 秒 v04 尾帧保持＋现有 SH02 前 5 秒，输出 6.0 秒/144 帧/无音轨，SHA-256 `053ebc17a9101011066a24c59b77b5e681f9613c7f9ab3fe2ee05806659efd4f`；实际 SH02 第 1 帧保持半埋电芯、三指悬停与土下暖光，局部 Gate 3 的 Q1/Q3/Q6 为 5/5、Q4 为 4/5；H3/queue/run 新增均为 0。
- SH01b 物化后 fake 全链路预检（2026-08-24）：首尾帧顺序、两张当前哈希、5 秒、768P 和 `first_last_frame` 均通过；fake 不连接 ComfyUI/H3，临时记录已移出生产 run 发现目录，真实项目保持 `awaiting_approval`、`run_id: null`。
- SH01c v06 遮挡切动作测试（2026-08-24–25）：用户选择重构；尾帧把仍夹持的电芯置于盆口内部并由前盆沿遮挡，土面无接触，风险降为 Amber 7。精确切点预演 6.0 秒/144 帧，SHA-256 `d9c71f970f3115180a135db17e484eecd916a009764263b25edee2928d8bb195`；三拍故事板预演 6.5 秒/156 帧，SHA-256 `4cece993679e9372587079b087e39ff4753e2b68681df27140e3627364def126`。审批前 fake+confirm 守卫退出 27 且未物化/未建 run；2026-08-25 当前 v06 哈希获素材批准后，`SC01_SH01c` 已物化并进入 `awaiting_approval`，仍无新 H3/queue/run。
- SH01c 付费生成与新拼接预览（2026-08-25）：用户在 5 秒 / 768P / 首尾帧费用闸门后回复“批准”，只提交一次。run `6dfdeada-df55-43e2-9381-9796fe2721f7`、prompt `69f02a61-bdf3-4bc2-bd29-34f25226fb8f` 成功，耗时 88.19175 秒，无重试；视频 SHA-256 `367367cfbf88ae23b2c133235f3585725a8f9f668d05b2676b9855b77291f121`。与 SH02 本地硬切预览为 10.0 秒/240 帧，SHA-256 `6ffd02e87f4ad636cda7d1b04e73a6ce0e86191c46d0da9ad80b4920d337df82`；拼接网络请求 0。
- 阶段 C 零费用证据（2026-08-23）：
  - `project validate` 通过：15 秒、3 镜头、每镜头 5 秒，项目 schema 有效。
  - `approvals.jsonl` 由 CLI 写入 6 条 `EVT:asset_approved`，逐条绑定上述 asset_id + SHA-256。
  - SH01/SH02/SH03 均已物化并再次通过单镜头 schema；SH01 的 R2V 引用顺序为 Image 1=M-7 角色参考、Image 2=SH01 批准首帧；SH02/SH03 为批准首尾帧 FLF。
  - 未带 `--confirm-cost` 的 SH01 fake 反向测试退出码 3、错误 `/errors/cost-confirmation-required`，`prompt_id=null`，只保留本地 `prepared` 审计记录，未提交 workflow。
  - 完整测试 `81 passed`；Ruff lint/format 与 `git diff --check` 通过；H3 创建请求 0、ComfyUI queue 0、视频生成 0。
- SH01 付费生成证据（2026-08-24）：
  - 用户回复“批准”被绑定为 SC01_SH01 一次提交；`EVT:shot_cost_approved` 记录 5 秒 / 768P。
  - run `ef5b11f1-0ccc-4f0a-9546-2ab293b7ffb5`、prompt `1d92805b-150b-453c-9830-9f17e8218cd9` 成功；耗时 88.184545 秒，无重试。
  - MP4 SHA-256 `02661dce84b8fbdefaf968be891d5419f441a308d4c52d3e622015556055a768`；1344×768、24fps、124 帧、5.1667 秒、1 条音轨。
  - Gate 2 抽帧 QC 为 84/100：身份、机位、光线、单一电芯和手臂结构通过；电芯提前停在花盆右上方，未到计划的土壤上方约 5 厘米，因此等待用户接受跳切省略或选择 FLF 修复。
- SH02 付费生成与两镜预览证据（2026-08-24）：
  - 用户明确要求“只生成 SH02，然后与 01 拼接”；只提交 SC01_SH02 一次，不生成 SH03，不自动重试。
  - run `1eb1524e-4dc7-4a67-b8d5-6d2ebb946526`、prompt `3bfc8182-1a3a-4fbe-905a-371ca3fba443` 成功；耗时 88.176974 秒。
  - MP4 SHA-256 `69d0d0c35b30125e1499f6e007bc64fa18d4e93edacda0a6ed490b263e7b5e9c`；820422 bytes；1344×768、24fps、124 帧、约 5.17 秒。
  - SH02 Gate 2 抽帧 QC 为 96/100：三指撤出并完全清框，电芯、陶盆、裂缝、花茎和暖光稳定。
  - 本地 PyAV 硬切预览为 10.0 秒、240 帧，SHA-256 `c3ddbecd6f28bf5fe4fa75c6bfc117c882821aa608da250f1f705888a565db54`；拼接阶段 ComfyUI/H3 请求 0。

## WI-007 — 已批准图片的 I2V / R2V 无费用纵向切片

- 状态：已完成
- 目标：让 schema v2 真实绑定本地已批准图片，支持首帧/可选尾帧与多参考图片两种单镜头工作流，并证明图片进入节点和 H3 payload，而不是只出现在提示词里。
- 关联设计：`REQ-REF-001`–`REQ-REF-004`；`API-REF-001`；`ADR-006`。
- 输入：角色图、单张分镜/首帧图、相对路径、SHA-256 和用途。
- 输出：schema v2；模式分派工作流构建器；图片资产校验；ComfyUI 图片上传；I2V/R2V 请求捕获测试；橘猫项目 v2 脚本。
- 依赖：WI-001–WI-005；已批准 `CHAR-orange-cat-v01`。
- 明确不做：本地参考视频/音频上传、多镜头拼接、任何真实付费生成。
- 验收条件：见 `DESIGN.md` v0.3 的三条引用资产 Gherkin；真实 ComfyUI 无费用 probe 必须包含对应节点；完整测试与 lint 通过。
- 发布目标：本机 mock + 无费用真实 ComfyUI 契约环。
- 验证命令：`pytest` 全套；`ruff check`；`video-flow validate`；真实 ComfyUI `probe`；自定义节点 H3 payload 捕获测试。
- 预期证据：`API-REF-001` 图片字节计数；`/prompt` 节点与连线快照；`mm_file://` 和 `role=first_frame/reference_image` 的脱敏 payload 断言；MiniMax 付费请求 0。
- 完成证据（2026-08-21）：
  - `script-i2v.yaml` 与 `script-r2v.yaml` 的真实图片相对路径和 SHA-256 校验通过；路径逃逸与哈希不符分别在网络前以 `/errors/reference-invalid` 拒绝。
  - 本地 HTTP 集成测试逐字节接收 `/upload/image`，R2V fake 提交证明两张图按 `Image 1`、`Image 2` 顺序连接 `LoadImage` 与 autogrow 输入。
  - 使用固定 ComfyUI Python 运行真实节点并拦截创建任务：路径 `/v2/video_generation`，首帧为 `mm_file://…` + `role=first_frame`，两张引用图均为 `role=reference_image`，网络请求 0。
  - 真实 ComfyUI probe：`configured=true`、`base_url_origin=https://metaso.cn`，6 个所需节点全部存在；实例随后关闭，未提交视频。
  - 完整测试 `53 passed`；ruff lint 与 format check 全绿；设计检查无警告。

## WI-008 — 本地参考视频与音频

- 状态：已完成
- 目标：实现 schema v3 的本地参考视频/音频载入、PyAV 时长/FPS 校验、run 隔离复制、顺序绑定和无费用 payload 测试。
- 关联设计：`REQ-MEDIA-001`–`REQ-MEDIA-004`；`API-MEDIA-001`；`ADR-010`。
- 输入：最多 3 段视频、3 段音频的相对路径/SHA-256/用途；固定 ComfyUI `LoadVideo`/`LoadAudio` 契约。
- 输出：schema v3；统一媒体模型；本地探测器；安全 staging；R2V 连线；H3 content 捕获测试。
- 依赖：WI-007；v0.4 设计批准。
- 明确不做：公开 URL/data URI、远程 ComfyUI、真实付费生成。
- 验收条件：无效时长/FPS/合计在付费门前失败；有效素材真实连接到 autogrow 输入并成为 `mm_file://` content；真实 H3 创建请求 0。
- 验证命令：完整 pytest/ruff；真实 ComfyUI `API-005`；自定义节点本地请求捕获。
- 完成证据（2026-08-21）：
  - 单镜头 schema 新增 v3，支持最多 3 段视频/3 段音频并保持 v1/v2 兼容；音频-only R2V、61fps、路径/哈希/格式/时长/合计边界均在 queue 前拒绝。
  - PyAV v16.1.0 已由 orchestrator `uv.lock` 固定；合法媒体复制到 run 隔离的 ComfyUI input 子目录，复制后复核 SHA-256，成功/失败终态清理，timed_out 保留。
  - API-format 工作流使用 `LoadVideo.file`/`LoadAudio.audio`，分别连接 `reference_videos.video_0`/`reference_audios.audio_0`。
  - 固定 ComfyUI 实例无费用 probe：LoadVideo、LoadAudio、MiniMaxH3ReferenceToVideoNode 均兼容，随后正常关闭；未提交 workflow。
  - 真实节点请求捕获：视频/音频均转为 `mm_file://`，role 分别为 `reference_video`/`reference_audio`，`/v2/video_generation` 网络请求 0。
  - 完整测试 `58 passed`；ruff lint 全绿。

## WI-009 — 多镜头项目契约、关键帧批准与安全模板

- 状态：已完成
- 目标：让 Codex 写出的 `project.yaml` 可机械校验、逐镜头物化，并能把已验证项目安全保存/实例化为模板。
- 关联设计：`REQ-PROJECT-001`、`REQ-PROJECT-003/004`、`REQ-TEMPLATE-001/002`；`API-PROJECT-001`、`API-TEMPLATE-001`；`ADR-007`、`ADR-011`。
- 输入：项目元数据、continuity bible、asset registry、shots 与当前素材哈希。
- 输出：`contracts/video-project.schema.json`；项目 validator/materializer；`approvals.jsonl`；template save/instantiate CLI。
- 依赖：WI-008；v0.4 设计批准。
- 明确不做：Jinja/Python 模板求值、复制 runs/outputs/批准、调用 LLM API。
- 验收条件：任何实际传入图片无当前哈希批准时 0 queue；模板实例化只重写三项元数据且不继承权限/运行；所有物化脚本再次通过单镜头 schema。
- 完成证据（2026-08-21）：
  - 新增 `contracts/video-project.schema.json`：项目元数据、continuity、asset registry、beat/pivot 镜头字段、cut/generation 时长、景别/机位/动作/首尾状态与 assembly 设置均可机械校验。
  - 项目语义校验覆盖资产/镜头 ID 唯一、cut 总时长目标 ±1s、trim 边界、最后镜头 end、引用 kind/slot 匹配、T2V 无脸例外及关键帧必须真实绑定。
  - `project materialize` 只物化一个 shot，把引用资产按哈希复制为自包含目录，并再次通过单镜头 schema；不同内容拒绝覆盖。
  - `asset approve --confirm` 追加记录 `EVT:asset_approved`，批准绑定 asset_id+SHA-256；素材和项目哈希更新后旧批准失效。
  - 2026-08-24 回归补强：FLF 首帧与尾帧、多参考图全部逐一检查当前哈希批准；CLI 在物化前先执行守卫。`SC01_SH01b` v04 尾帧未批准的 fake+confirm 测试退出 27，`/errors/keyframe-approval-required`，run/queue/H3 创建均为 0。
  - template save/instantiate 只复制 project.yaml 与声明资产，实例化只重写 project_id/title/source_idea；approvals、runs、outputs、`.env` 均不复制。
  - 完整测试 `64 passed`；ruff lint 全绿。

## WI-010 — Beat/Pivot 长视频拆镜与逐镜头执行

- 状态：已完成
- 目标：Codex 根据创意/目标时长自主设计节拍与镜头，CLI 校验拆镜约束并以 `next/render-shot` 严格逐镜头推进。
- 关联设计：`REQ-PROJECT-001/002`、`REQ-COST-001/002`；`ADR-008`、`ADR-009`。
- 输入：目标时长、节拍、镜头功能、景别/角度/运动、动作、首尾状态、引用素材。
- 输出：逐镜头计划报告；确定性 shot script；project next/status；单 shot 费用确认事件。
- 依赖：WI-009；v0.4 设计批准。
- 明确不做：固定每 15s 机械切块、H3 多镜头 timestamp prompt、batch render、自动推进或自动重试。
- 验收条件：每镜头 5–15s、一个主要动作/一个 camera behavior；cut 总时长误差≤1s；SH01 成功后 SH02 无新确认时创建请求 0。
- 完成证据（2026-08-21）：
  - `project next` 只返回按剧本顺序的首个未成功候选、完整 prompt/模式/时长/分辨率和 `submits_workflow=false`；不会创建 ComfyUI 或 H3 请求。
  - `project status` 从本地 run JSON 汇总逐镜头 `awaiting_approval/queued/running/timed_out/failed/succeeded`，全部成功后进入 `ready_to_assemble`。
  - `project render-shot` 严格接受一个 `shot_id`；后镜头只有在所有前镜头成功后才解锁，已有 queued/running/timed_out 时阻止任何新付费提交，失败后也不会自动重试或推进。
  - 有脸镜头在当前关键帧哈希未批准时不创建 run 且 fake submission 为 0；SH01 成功后查询 SH02 仍为 0 次新增提交，SH02 未带新 `--confirm-cost` 时同样为 0。
  - 每次确认写入绑定 `run_id/project_id/shot_id` 的 `EVT:shot_cost_approved`；真正排队后写入同一镜头的 `EVT:render_queued` 与 prompt_id。
  - 完整本地测试 `69 passed`；ruff lint、修改文件 format 与 `git diff --check` 全绿；真实 H3 创建请求 0。

## WI-011 — PyAV 本地成片与可重建清单

- 状态：已完成
- 目标：把已成功镜头按裁剪点和顺序在本地统一编码并硬切为 H.264/AAC MP4，保存完整来源 manifest。
- 关联设计：`REQ-ASSEMBLY-001/002`；`API-ASSEMBLY-001`；`ADR-012`。
- 输入：成功 run_id、源 MP4/SHA-256、trim in/out、项目画幅/帧率。
- 输出：原子成片、assembly run JSON、来源 manifest；无音轨时补静音。
- 依赖：WI-010；PyAV macOS arm64 无费用探针；v0.4 设计批准。
- 明确不做：淡化/特效/字幕/调色/非线性编辑器项目、真实付费生成。
- 验收条件：两段合成夹具 A/V 可播放、时长在帧级容差内；源哈希变化不发布成片；全过程 ComfyUI/H3 请求 0。
- 完成证据（2026-08-21）：
  - 新增 `assemble project.yaml` 本地命令；只读取带明确 shot_id、`succeeded` 状态和 artifact SHA-256 的 run，不依赖 ComfyUI adapter，也没有 H3 网络路径。
  - PyAV 按项目镜头顺序执行 `trim_in_seconds + cut_duration_seconds`，流式统一为 24fps、首源项目画幅、H.264 yuv420p 和 48kHz AAC；无音轨镜头补等长双声道静音。
  - 两段 32×32 合成夹具输出 48 帧、96000 音频采样、2 秒 H.264/AAC MP4；第一段合成音频可解码为非静音，第二段无源音轨仍保持完整 A/V 时长。
  - 每次拼接创建独立 assembly_id 与 `pending → running → succeeded/failed` 原子 JSON；成功事件含项目、源数量、时长和输出哈希。
  - manifest 完整记录有序 shot_id/run_id、run 与源路径、源哈希/时长/音轨、裁剪点、输出编码/尺寸/帧数/采样数和输出 SHA-256，可逐源重新定位并复核。
  - 源在预检前或编码后最终发布前被修改时均返回 `/errors/assembly-source-invalid`，清理 `.part`/最终 MP4 并保留失败 assembly record。
  - 完整本地测试 `73 passed`，ruff 与 `git diff --check` 全绿；ComfyUI/H3 请求 0。

## WI-012 — 新功能零费用纵向演练与文档

- 状态：已完成
- 目标：使用合成图/视频/音频与 fake adapter 演练“模板实例化→镜头计划→逐镜头确认模拟→本地成片”。
- 关联设计：M10 与全部 v0.4 验收场景。
- 依赖：WI-008–WI-011。
- 明确不做：任何真实 H3 创建请求；设计批准不等于未来镜头费用批准。
- 验收条件：完整测试/lint/format/设计检查全绿；脱敏证据证明真实付费请求 0；README 提供可复制中文 Codex 提示词和逐镜头批准说明。
- 完成证据（2026-08-21）：
  - 合成图片、2 秒视频和 2 秒音频经安全模板实例化；新实例无批准，批准当前关键帧哈希后才解锁两个有脸镜头。
  - SH01 单独确认并成功后，`project next` 只展示 SH02；SH02 未确认时 fake submission 保持 1，单独确认后才变为 2，最终本地 H.264/AAC 成片成功。
  - 第二镜头的真实 API-format fake 工作流同时包含 LoadImage、LoadVideo、LoadAudio 与 MiniMaxH3ReferenceToVideoNode；run 结束后隔离媒体已清理。
  - 固定节点请求捕获再次证明图片/视频/音频进入 `/v2/video_generation` 的 `mm_file://` 与对应 role，`network_requests=0`。
  - 新增可机械校验的三镜头无脸示例、完整多镜头中文 Codex 提示词，以及剧本→角色/关键帧→逐镜头批准→拼接→模板复用文档；`cinematic-director` 规则明确映射到 beat/pivot、blocking、终态和 continuity。
  - 规格复核补强：物化脚本带 `project_shot_id` 且禁止通用 `render` 绕过项目闸门；有脸 FLF 关键帧必须等于首帧；每镜头 pivot 成为必填契约；视频 FPS 严格限定 `23.976–60.000`；timed_out 只在恢复至终态后清理 staging。
  - 无费用节点捕获不再伪造媒体上传函数；图片实际转为 PNG，视频实际调用 `save_to(MP4/H264)`，音频实际编码为 MP3，仅最外层传输口返回合成 `mm_file://`；上传字节非空且 `network_requests=0`。
  - 完整测试 `81 passed in 4.52s`；ruff lint/format、design-doc lint、示例 project validate、`git diff --check` 全绿；真实 H3 请求 0。

## WI-001 — 无费用 CLI 纵向切片

- 状态：已完成
- 目标：从 YAML 脚本校验到 fake ComfyUI 成功输出 MP4 和 run JSON，证明模块 seam 可用且不产生真实费用。
- 关联设计：`REQ-001`、`REQ-002`、`REQ-003`、`REQ-004`、`REQ-006`；`ADR-003`、`ADR-005`。
- 输入：`contracts/video-script.schema.json`、一份有效 fixture、一组无效 fixture。
- 输出：独立 `orchestrator/` uv 项目；`validate`、`render --fake`、`status` CLI；工作流构建器；原子 run store；fake adapter。
- 依赖：无。
- 明确不做：真实 HTTP/WebSocket、ComfyUI 安装、Token、付费 API、首尾帧/多镜头。
- 验收条件：
  - 无效时长/枚举/额外字段在发网前拒绝，错误带字段路径。
  - 有效脚本经 fake adapter 生成非空 MP4，run 状态为 `succeeded`。
  - 未给付费确认时，即使 fake adapter 也不得 submit。
  - 工作流 Key 节点 token 为空。
- 发布目标：本地 mock，0 付费请求。
- 验证命令：
  - `uv sync --project orchestrator --extra dev`
  - `uv run --project orchestrator pytest -c orchestrator/pyproject.toml orchestrator/tests`
  - `uv run --project orchestrator video-flow validate examples/single-shot/script.yaml`
  - `uv run --project orchestrator video-flow render examples/single-shot/script.yaml --fake --confirm-cost`
- 预期证据：pytest 全绿；CLI 退出 0；非空 MP4 与脱敏 run JSON；付费网络调用计数=0。
- 完成证据（2026-08-21）：
  - `uv run --project orchestrator pytest -c orchestrator/pyproject.toml orchestrator/tests` → `12 passed in 0.07s`。
  - `ruff check` → `All checks passed!`；`ruff format --check` 通过。
  - 样例 `examples/single-shot/script.yaml` 校验退出 0。
  - fake run `27fd3058-f64f-43ea-91d5-d9755d51b80e` 经 `prepared → queued → running → succeeded`，产物 31 bytes，`source=fake`、网络请求 0。
  - run JSON 无 `prompt`/`token` 键；工作流 Key 节点 `base_url`/`token` 均为空。

## WI-002 — 节点环境密钥与健康端点

- 状态：已完成
- 目标：修改上游 Key 节点，支持 ComfyUI 进程环境优先解析，并提供不泄漏密钥特征的 `/minimax_h3/health`。
- 关联设计：`REQ-007`；`API-006`；`ADR-004`；`RB-002`。
- 输入：`MINIMAX_H3_TOKEN`、`MINIMAX_H3_BASE_URL`（测试使用合成值）。
- 输出：纯配置解析函数；Key 节点环境优先级；loopback 健康路由；密钥守卫测试。
- 依赖：WI-001 的工作流快照和守卫测试框架。
- 明确不做：macOS Keychain、远程鉴权、真实 Token 验证。
- 验收条件：环境值优先于 UI 输入；响应只有 configured 和脱敏 origin；Token 不出现于工作流、日志、错误、run JSON 或 Git diff。
- 发布目标：本地节点单元测试，0 付费请求。
- 验证命令：`uv run --project orchestrator pytest -k 'credential or secret or health'`、`git diff --check`。
- 预期证据：合成 Token 扫描 0 命中；健康响应快照无敏感特征。
- 完成证据（2026-08-21）：
  - 在 `orchestrator/` 执行完整测试 → `20 passed`；凭证、节点 AST 和健康路由守卫均通过。
  - 环境变量优先于 UI 回退值，`ResolvedCredential.__repr__` 不显示 Token。
  - 健康快照严格为 `configured` 与 `base_url_origin`，合成 Token 不出现在序列化结果中。
  - Key 节点继续兼容原 UI 输入，但工作流模板中的 Token 保持空值；所有验证均为本地测试，付费请求 0。

## WI-003 — 真实 ComfyUI 适配器（不调 H3）

- 状态：已完成
- 目标：实现 `API-001`–`API-006` 的 HTTP/WebSocket/history/download 适配器及断线恢复。
- 关联设计：`REQ-003`、`REQ-004`、`REQ-006`、`REQ-007`；`ENT-RenderJob` 状态机。
- 输入：WI-001 模块接口，WI-002 健康端点。
- 输出：`AiohttpComfyAdapter`；本地 fake HTTP/WebSocket 服务集成测试；恢复 `status` 命令。
- 依赖：WI-001、WI-002。
- 明确不做：启动真实 ComfyUI、调用 H3、非 loopback 服务。
- 验收条件：POST 不自动重试；WebSocket 断线后仅用 history 恢复；MP4 `.part` 原子落盘；超时保留 prompt_id。
- 发布目标：本地集成测试，0 付费请求。
- 验证命令：`uv run --project orchestrator pytest -m integration`。
- 预期证据：状态迁移快照；断线恢复时 submit 计数仍为 1。
- 完成证据（2026-08-21）：
  - `pytest -m integration` 最终 → `13 passed`；最终完整套件 → `45 passed`，全部使用本机临时 HTTP/WebSocket 服务。
  - WebSocket 主动断开后状态经 history 恢复为 `queued → running → succeeded`，`POST /prompt` 计数严格为 1。
  - 下载计数严格为 1，兼容 ComfyUI `SaveVideo` 的 `images` history 键；最终 MP4 非空且目录无 `.part` 残留，超时事件保留原 `prompt_id`。
  - 非 loopback、HTTPS、带凭证或路径的 ComfyUI 地址在发网前拒绝；本阶段 MiniMax 请求 0。

## WI-004 — 可重建本地 ComfyUI 运行时

- 状态：已完成
- 目标：在 `.runtime/` 安装并锁定 ComfyUI v0.30.0，以 loopback 无头启动，加载当前节点并通过无费用契约探测。
- 关联设计：`REQ-005`；`API-005`、`API-006`；`ADR-002`；`RB-001`。
- 输入：ComfyUI v0.30.0 Git tag；Python 3.12；当前仓库节点。
- 输出：幂等 setup/start/stop/probe 命令；锁定文件；节点加载证据。
- 依赖：WI-002、WI-003；磁盘与网络。
- 明确不做：下载 H3 模型、LAN 监听、调用付费端点、默认升级 v0.33.3。
- 验收条件：两次独立启动后 `API-005` 节点存在；`API-006` 在无 Token 时返回 configured=false；监听只为 127.0.0.1。
- 发布目标：本机无费用契约环。
- 验证命令：`video-flow comfy setup`、`video-flow comfy start`、`video-flow probe`、`lsof -nP -iTCP:8188 -sTCP:LISTEN`。
- 预期证据：锁定 commit/tag、启动日志节点清单、脱敏 probe JSON、loopback 监听。
- 完成证据（2026-08-21）：
  - `comfy setup` 固定 `v0.30.0` / `b1693ecba9f5b65f8c80ab36b195ab963ec92413` / Python 3.12.14，并使用 macOS arm64 uv 依赖锁。
  - 两次独立启动 PID 为 `36446`、`37837`；第二次 probe 的 3 个所需节点输入契约均兼容，`missing_nodes=[]`。
  - `/minimax_h3/health` 返回 `configured=false` 与 `https://metaso.cn`，未加载真实 Token，未提交工作流，MiniMax 请求 0。
  - `lsof` 证明只监听 `127.0.0.1:8188`；运行时约 1.4GB 磁盘、空闲态约 539MiB RSS，无本地视频模型。
  - 审查修复后的完整测试 → `45 passed`；启动日志无节点导入错误（仅记录可选 Triton 不可用）。

## WI-005 — Codex 使用文档与样例

- 状态：已完成
- 目标：让用户可以复制一段中文提示词，由 Codex 生成脚本并安全运行整个工作流。
- 关联设计：`REQ-001`–`REQ-007`；M5。
- 输入：已验证 CLI 和运行时。
- 输出：README 快速开始、`.env.example`、单镜头脚本样例、可复制 Codex 提示词、错误恢复手册。
- 依赖：WI-001–WI-004。
- 明确不做：声称已完成付费验证；在示例中放真 Token。
- 验收条件：新手步骤与实际命令一致；示例脚本通过 Schema；付费门和密钥责任清楚。
- 发布目标：本地使用文档。
- 验证命令：README 命令冒烟；`video-flow validate examples/single-shot/script.yaml`。
- 预期证据：完整命令记录和样例校验退出 0。
- 完成证据（2026-08-21）：
  - README 已增加 Codex 本地链路与快速开始；`docs/CODEX_WORKFLOW.md` 覆盖安装、密钥、逐次付费门、无费用演练和故障恢复。
  - `.env.example` 只含空 Token；文档明确 Codex 桌面任务不需要额外 OpenAI API，且禁止把 Token 发到聊天或工作流。
  - 样例校验退出 0；fake run `32d0c05c-bbaf-47a2-99e7-d10fb7e01da9` 成功生成 31-byte 标记 MP4，网络请求 0。
  - 文档所列格式、lint 与完整测试命令均通过（审查后 `45 passed`）；未声称已完成付费验证。

## 固定基线审查闭环

- 基线：`upstream/main`（`0d1c72b1d80a54237b40adb111ae74d7fe38f4b4`）；规格源：`DESIGN.md`、`WORK_ITEMS.md`。
- 已修复：ComfyUI 元数据版本矛盾、真实 `SaveVideo` history 键、全局付费互斥锁、H3 origin 白名单、`.env` 0600 守卫、超时 status 恢复、稳定错误码与 run_id、HTTP 硬截止/只读重试、`EVT:*` 运行事件和本地数据增长警告。
- 仍为判断性重构建议：集中节点契约常量、拆分 CLI handler、为输出引用增加值对象、把脚本规范化序列化移入 `VideoScript`；这些不阻塞 MVP 安全门。
- 复验：`ruff` 全绿；完整测试 `45 passed`，其中本地 HTTP/WebSocket 集成测试 `13 passed`；真实 ComfyUI probe 无费用通过。

## WI-006 — 一次付费 live smoke

- 状态：已完成
- 目标：生成并归档一个 5s/768P MP4。
- 关联设计：`REQ-003`、`REQ-004`、`REQ-006`、`REQ-007`；M4。
- 输入：已批准的最终 YAML；用户本地 `.env`；可用余额。
- 输出：一个 MP4、脱敏 run JSON、验收与复盘证据。
- 依赖：WI-001–WI-005 全部完成；新的用户费用批准。
- 明确不做：第二次自动重试、2K、超过 5s、多镜头。
- 验收条件：与 `DESIGN.md` 的端到端 Gherkin 场景一致。
- 发布目标：本机 live smoke，恰好 1 个付费任务。
- 验证命令：在展示最终参数后再生成，命令不预先写入文档以防误触。
- 预期证据：`EVT:render_succeeded`；非空 MP4；Token 扫描 0 命中。
- 完成证据（2026-08-21）：
  - 用户在审阅 5 秒、768P、16:9、首帧生视频参数及预计 `0.45–0.50 元`费用后，明确要求生成；仅提交 `script-i2v.yaml` 一次。
  - 唯一 run `fa221745-70d4-4308-9326-3e4a611490e4`，唯一 ComfyUI prompt `7907365f-5cac-484b-a8f8-9f94f4ffa6af`，状态 `prepared → queued → running → succeeded`，没有自动重提。
  - 成片 `orange-cat-dance-i2v.mp4` 为 H.264 + AAC、1344×768、24fps、约 5.17 秒、684635 bytes；SHA-256 `8e9990eb9e45eebbc3786604e64c022ea019153beb0218879a27db4a6d18d8e7`。
  - `EVT:secret_guard_passed` 扫描 2 个提交载荷；run JSON 无 Token/API Key/Authorization 命中；`EVT:render_succeeded.elapsed_seconds=68.132281`。
  - 六帧视觉抽查确认角色、客厅和固定机位连续，左右舞步、转身及双爪举起收尾均可见；ComfyUI 已在验收后关闭。
