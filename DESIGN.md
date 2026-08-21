# Codex 驱动的 MiniMax H3 单镜头视频工作流 设计文档

## 1. 元信息 / 变更记录

| 字段 | 值 |
| --- | --- |
| 状态 | 已批准（v0.3 引用图像纵向切片） |
| 项目画像 | 个人工具（单人使用与维护，无对外用户、无值守运营） |
| Owner | Wph |
| 评审人 | Wph |
| 最后更新 | 2026-08-21 |
| 关联 | 上游 `meta-sota/ComfyUI-MiniMaxH3-API@0d1c72b` · 分支 `codex/mvp-t2v` · 脚本契约 `contracts/video-script.schema.json` |

变更记录：

| 日期 | 版本 | 改动 | 作者 |
| --- | --- | --- | --- |
| 2026-08-21 | v0.1 | 记录已批准的 Codex 驱动、文生视频、单镜头和无头 ComfyUI 架构草案 | Codex |
| 2026-08-21 | v0.2 | 用户批准详细设计、`ADR-004` 及交付面项目级临时规范 | Wph / Codex |
| 2026-08-21 | v0.3 | 用户批准“脚本→角色图→分镜图→视频”顺序，并放行首帧图生视频与多参考图片生视频的无费用实现 | Wph / Codex |

## 2. 背景 / 目标 / 非目标

- 背景：上游仓库可在 ComfyUI 中调用 MiniMax H3 兼容 API，但缺少“从创意到结构化脚本、再到无头提交与结果归档”的本地闭环。
- 目标：用户必须能让 Codex 按“脚本/剧本→批准角色图→批准分镜/首帧→视频”的顺序生成可编辑、可校验的单镜头项目；CLI 必须支持文本生视频、首帧/可选尾帧生视频及多参考图片生视频，并保存可追溯的运行记录。
- 非目标：不调用 OpenAI API；v0.3 不做本地参考视频/音频上传、多镜头成片拼接、Web UI、多用户、远程 ComfyUI、并发批处理或可复现 seed（上游 H3 v2 实际不发送 seed）。参考视频/音频的上游节点契约必须先记录并做后续工作项，不得在尚未实现时伪装为已支持。

规模画像：

| 维度 | 估算 | 依据 / 假设 |
| --- | --- | --- |
| 用户量 | 1 人；峰值并发 1 | 个人工具；若扩展到 2 人或远程访问必须重估鉴权和隔离 |
| 请求量 | 每次人工发起 1 个付费任务；预期每日 0–5 次 | 单镜头创作流程；超过 20 次/日时重估限流与成本预算 |
| 数据量 | 每次 1 份 YAML、1 份 JSON 记录、1 个 MP4；12 个月小于 100 次运行 | 超过 100 次或输出目录 10GB 时重估归档策略 |
| 分布与形态 | 单台 macOS Apple Silicon；全部控制面只绑定 loopback | 不需要 CDN、数据库或远程服务 |

## 3. 成功指标 / 验收阈值

| 指标 | 定义 | 当前 | 目标 | 由哪些事件算 |
| --- | --- | --- | --- | --- |
| 脚本首次校验通过率 | 首次 validate 成功的脚本 / 所有新脚本 | 无基线 | 验收样例 100% | `EVT:script_validated` / `EVT:script_validation_failed` |
| 端到端完成 | 一次已确认付费的正式冒烟生成成功并下载 MP4 | 未验证 | 1/1 成功 | `EVT:render_succeeded` / `EVT:render_failed` |
| 密钥零入库 | 受跟踪文件和提交 diff 中的真实 Token 数 | 0 | 必须为 0 | `EVT:secret_guard_passed` / `EVT:secret_guard_failed` |

## 4. 术语表 / 统一语言

| 术语 | 定义 | 代码/字段标识 | 对应实体 |
| --- | --- | --- | --- |
| 视频项目 | 一个创意及其脚本、运行和输出的本地目录 | `video_project` | `ENT-VideoProject` |
| 视频脚本 | Codex 生成、用户可编辑、CLI 可校验的 YAML | `video_script` | `ENT-VideoScript` |
| 渲染任务 | 一次经 ComfyUI 排队并调用 H3 的付费生成 | `render_job` | `ENT-RenderJob` |
| 运行记录 | 不含密钥的请求参数、状态、错误和输出元数据 | `run_record` | `ENT-RunRecord` |
| 付费门 | 真正调用 H3 前的显式确认条件 | `cost_gate` | `ENT-RenderJob` |
| 角色主参考图 | 经用户批准、用于锁定角色身份的中性图片，不等同于视频首帧 | `character_identity` | `ENT-ReferenceAsset` |
| 视频首帧 | 已批准的具体场景构图与开场姿势，传给 H3 时角色为 `first_frame` | `first_frame` | `ENT-ReferenceAsset` |
| 多参考图片 | 按脚本顺序传给 H3 的图片集合，提示词用 `Image 1..N` 精确引用 | `reference_images` | `ENT-ReferenceAsset` |

## 5. 功能清单与需求 ID

| ID | 功能 | 对应目标 | 优先级 |
| --- | --- | --- | --- |
| `REQ-001` | Codex 根据用户创意生成符合契约的单镜头 YAML（无对外 API，见时序“写入脚本”） | 内容脚本 | P0 |
| `REQ-002` | CLI 必须在提交前校验脚本并给出可定位错误（无对外 API，见状态机 `[*] → prepared`） | 防止无效付费请求 | P0 |
| `REQ-003` | CLI 必须通过本地 ComfyUI 提交文生视频工作流 | 生成闭环 | P0 |
| `REQ-004` | CLI 必须监控任务、下载 MP4 并写入运行记录 | 可追溯结果 | P0 |
| `REQ-005` | 项目必须能用锁定的 Git/uv 基线在本机重建，并通过 `API-005` 证明节点契约可用 | 可维护开发 | P0 |
| `REQ-006` | 每个真实 H3 任务必须经过付费门，不得因 validate/test 自动产生费用（无对外 API，见时序付费门） | 成本安全 | P0 |
| `REQ-007` | Token 必须只由本地环境提供，不得进入脚本、工作流、运行记录或 Git（见 `API-006` 与时序“密钥守卫”） | 密钥安全 | P0 |
| `REQ-REF-001` | schema v2 必须记录生成模式及相对路径+SHA-256 的已批准图片资产，并在付费门前验证路径、类型与哈希（无对外 API，见时序“校验引用资产”） | 视觉资产可追溯 | P0 |
| `REQ-REF-002` | 首帧/可选尾帧模式必须使用 `MiniMaxH3FirstLastFrameNode`，并把图片连到 `first_frame`/`last_frame` 输入 | 图生视频真实引用 | P0 |
| `REQ-REF-003` | 多参考图片模式必须使用 `MiniMaxH3ReferenceToVideoNode`，保持图片顺序，并要求 prompt 使用 `Image 1..N` | 多参考真实引用 | P0 |
| `REQ-REF-004` | 无费用测试必须同时证明本地图片上传到 ComfyUI、API-format 图存在真实连线、节点把素材上传为 `mm_file://{file_id}`，且 H3 `content` 的 role 正确 | 防止“只在提示词声称引用” | P0 |

## 6. 总体架构

```mermaid
flowchart LR
  user[Wph] --> codex[Codex]
  codex --> script[(projects/project_id/script.yaml)]
  codex --> refs[(approved character and storyboard PNGs)]
  user --> cli[video-flow CLI]
  script --> cli
  refs --> cli
  schema[JSON Schema] --> cli
  cli --> comfy[ComfyUI loopback server]
  env[Local env secrets] --> comfy
  comfy --> node[MiniMax H3 custom node]
  node --> h3[metaso MiniMax H3 compatible API]
  h3 --> node
  comfy --> cli
  cli --> records[(run JSON and MP4)]
```

模块与接口：

- `script_contract` 是脚本 seam；字段语义以“数据字典”为唯一权威，调用者通过其可执行投影 `contracts/video-script.schema.json` 使用。
- `comfy_adapter` 是 ComfyUI seam；对外只暴露 `probe` 和 `render` 两个高层操作，HTTP/WebSocket/历史查询均隐藏在实现内。
- `run_store` 是本地归档 seam；以 `run_id` 原子写入状态和输出元数据。
- `reference_asset` 是图片素材 seam；脚本只保存相对路径、用途和 SHA-256。CLI 必须在付费门前校验，再通过 `API-REF-001` 上传到本地 ComfyUI input，工作流只使用 ComfyUI 返回的文件名。
- 测试必须用 fake ComfyUI adapter 走与真实运行相同的模块接口，不得在业务层散落 HTTP mock。

交付面与 owning 规则：

| 交付面 | owning Skill / 规则 | 本期处理 |
| --- | --- | --- |
| 项目编排与闸门 | `building-products-with-agents` | 按设计→工作项→实现→评审推进 |
| 共享设计 | `design-doc` | 本文档为单一事实源 |
| 模块 seam 和可测试性 | `codebase-design` | 采用上述三个深模块 |
| Python CLI / API 适配 | 已批准项目级临时规范 | Python 3.12 + uv；类型标注；纯领域逻辑不发网；外部调用只经 adapter；pytest 覆盖端口错误 |
| 数据与契约 | 已批准项目级临时规范 | “数据字典”是字段语义权威；JSON Schema 2020-12 是受机械校验的可执行投影；运行记录只增不改；不引入数据库 |
| AI 内容安全 | 已批准项目级临时规范 | Codex 不自动提交；CLI 在付费门前展示最终 prompt；用户确认内容与平台条款 |
| 安全/隐私 | 已批准项目级临时规范 | loopback-only；环境变量密钥；日志脱敏；禁止提交 `.env`；不引入非必要遥测 |
| 基础设施/部署 | 已批准项目级临时规范 | 项目本地无头 ComfyUI；锁定 Git commit/tag；运行目录不入库；不对 LAN 监听 |
| Web/移动 UI | N/A | 首版无 UI，不加载 UI Skills |

## 7. 数据模型 / 领域实体

```mermaid
erDiagram
  VIDEO_PROJECT ||--|| VIDEO_SCRIPT : owns
  VIDEO_PROJECT ||--o{ RENDER_JOB : starts
  VIDEO_PROJECT ||--o{ REFERENCE_ASSET : approves
  VIDEO_SCRIPT ||--o{ REFERENCE_ASSET : binds
  RENDER_JOB ||--|| RUN_RECORD : records
  RUN_RECORD ||--o| VIDEO_ARTIFACT : points_to
  VIDEO_PROJECT {
    string project_id PK
    string title
  }
  VIDEO_SCRIPT {
    string project_id PK_FK
    int schema_version
    string prompt
    int duration_seconds
    string generation_mode
  }
  REFERENCE_ASSET {
    string relative_path PK
    string sha256
    string purpose
  }
  RENDER_JOB {
    uuid run_id PK
    string project_id FK
    string status
    string prompt_id
  }
  RUN_RECORD {
    uuid run_id PK_FK
    datetime created_at
    string error_type
  }
  VIDEO_ARTIFACT {
    uuid run_id PK_FK
    string local_path
    int size_bytes
  }
```

- `ENT-VideoProject`：`projects/{project_id}/` 下的逻辑容器。
- `ENT-VideoScript`：完整字段语义权威见“数据字典”，机器可执行投影见 `contracts/video-script.schema.json`。
- `ENT-RenderJob`：状态机见“状态机”节。
- `ENT-ReferenceAsset`：用户批准的本地图片；角色图、首帧和多参考图片是不同 purpose，不允许因文件相同而混淆语义。
- `ENT-RunRecord`：每次运行的 JSON 记录，不含 Token。
- `ENT-VideoArtifact`：成功时的本地 MP4 元数据投影，无独立生命周期。

## 8. 接口契约 (API-first)

本工具无入站 HTTP API。`contracts/video-script.schema.json` 是产品自有机器契约（JSON Schema 2020-12）；下列 `API-*` 是 `comfy_adapter` 消费的本地 ComfyUI 接口摘要，实现必须通过 adapter 封装版本差异。

- **`API-001` queuePrompt** — 实现 `REQ-003`
  - 方法/路径：`POST http://127.0.0.1:8188/prompt`
  - 权限：见 `ROLE-Operator`；ComfyUI 必须只绑定 loopback。
  - 请求：`prompt` 为 API-format 节点图，`client_id` 为本次 CLI UUID；Key 节点的 token 必须为空，由 ComfyUI 进程环境解析。
  - 响应：`prompt_id`、`number`、`node_errors`；HTTP 非 2xx、缺 `prompt_id` 或 `node_errors` 非空均视为拒绝。
  - 幂等：ComfyUI 无客户端幂等键；CLI 必须先持久化 `run_id`，收到后立即持久化 `prompt_id`，不自动重试 POST。
  - 超时/缓存：10s；不缓存。
- **`API-002` watchExecution** — 实现 `REQ-004`
  - 方法/路径：`GET ws://127.0.0.1:8188/ws?clientId={client_id}`
  - 语义：只处理与本次 `prompt_id` 匹配的 `execution_start`、`executing`、`executed`、`execution_error`事件；断线后转 `API-003` 轮询，不重提交。
  - 超时/缓存：整体 1800s；不缓存。
- **`API-003` getHistory** — 实现 `REQ-004`
  - 方法/路径：`GET http://127.0.0.1:8188/history/{prompt_id}`
  - 语义：查询终态与输出文件元数据；5s 超时，可按 2s→5s→10s 有界轮询，总时间受 1800s 截止。
  - 缓存：不缓存；只读，断线可重试。
- **`API-004` downloadOutput** — 实现 `REQ-004`
  - 方法/路径：`GET http://127.0.0.1:8188/view?filename=...&subfolder=...&type=output`
  - 语义：使用 `API-003` 返回的元数据下载，先写 `.part` 后原子改名为 `output_name`。
  - 超时/缓存：120s；不缓存；读取失败可重试 2 次。
- **`API-005` probeNodes** — 实现 `REQ-003` / `REQ-005`
  - 方法/路径：`GET http://127.0.0.1:8188/object_info`
  - 语义：付费门前必须确认 `MiniMaxH3KeyNode` 与 `MiniMaxH3TextToVideoNode` 存在且输入契约兼容。
  - 超时/缓存：5s；单次运行内可缓存，不跨运行持久化。
- **`API-006` probeCredential** — 实现 `REQ-006` / `REQ-007`
  - 方法/路径：`GET http://127.0.0.1:8188/minimax_h3/health`
  - 权限：只允许 loopback；响应不含 Token、Token 前缀/长度/哈希或可逆推索引。
  - 响应：`200 { "configured": true|false, "base_url_origin": "https://metaso.cn" }`；`base_url_origin` 只保留 scheme + host，用于防止误投到未批准端点。
  - 语义：只读 ComfyUI 进程已解析的环境配置；`configured=false` 必须在付费门前失败。
  - 超时/缓存：5s；不跨运行缓存。
- **`API-REF-001` uploadReferenceImage** — 实现 `REQ-REF-001`–`REQ-REF-004`
  - 方法/路径：`POST http://127.0.0.1:8188/upload/image`（multipart）。
  - 权限：见 `ROLE-Operator`；只允许 loopback。
  - 请求：字段 `image` 为已通过 SHA-256 校验的 PNG/JPEG/WebP；`type=input`；`subfolder=video_flow/{project_id}/{run_id}`；`overwrite=false`。
  - 响应：必须包含安全的 `name`、`subfolder`、`type=input`；工作流 `LoadImage.image` 使用 `{subfolder}/{name}`。
  - 幂等：相同内容由 ComfyUI 内容哈希去重；CLI 对同一资产每次 run 最多上传一次。
  - 超时/缓存：120s；不缓存；上传失败不得调用 `API-001`。

演进与弃用：自有脚本契约用整数 `schema_version`，当前 `1`；增加可选字段为兼容，删字段/改类型/收紧枚举必须新版本并保留老版读取至少一个本地发布周期。ComfyUI 外部契约由适配器兼容，只对本 CLI 承诺；当前无 deprecated 自有字段。

## 9. 数据字典

下表是 `ENT-VideoScript`、`ENT-RenderJob` 和密钥字段语义的唯一权威；`contracts/video-script.schema.json` 是脚本字段的机器可执行投影，必须由防漂移检查与本表保持一致。

| 字段 | API/YAML 名 | 存储名 | 类型 | 必填 | 枚举/约束 | 单位/精度 | PII |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 契约版本 | `schema_version` | 同名 | integer | 是 | 当前只允许 `1` | — | 否 |
| 项目 ID | `project_id` | 目录名 | string | 是 | 2–64 位小写字母/数字/`_`/`-` | — | 否 |
| 标题 | `title` | 同名 | string | 是 | 1–120 字符 | 字符 | 否 |
| 原始创意 | `source_idea` | 同名 | string | 是 | 1–2000 字符 | 字符 | 可能，用户输入不做自动检测 |
| H3 提示词 | `prompt` | 同名 | string | 是 | 1–5000 字符 | 字符 | 可能，依内容而定 |
| 时长 | `duration_seconds` | 同名 | integer | 是 | 5–15 | 秒 | 否 |
| 宽高比 | `ratio` | 同名 | enum | 是 | `16:9`/`4:3`/`1:1`/`3:4`/`9:16`/`21:9`；未知值拒绝提交 | — | 否 |
| 分辨率 | `resolution` | 同名 | enum | 是 | `768P`/`2K`；未知值拒绝提交 | — | 否 |
| 水印 | `watermark` | 同名 | boolean | 是 | true/false（配置值，非生命周期，不建状态机） | — | 否 |
| 输出名 | `output_name` | 文件名 | string | 是 | 安全文件名且以 `.mp4` 结尾 | — | 否 |
| 生成模式 | `generation_mode` | 同名 | enum | schema v2 是 | `text_to_video`/`first_last_frame`/`reference_to_video`；未知值拒绝 | — | 否 |
| 引用图片路径 | `path` | 不单独存储 | string | 使用图片模式时是 | 相对 `script.yaml` 所在目录；禁止绝对路径和 `..`；扩展名 PNG/JPEG/WebP | — | 可能，用户图片内容 |
| 引用图片哈希 | `sha256` | 同名 | string | 使用图片模式时是 | 64 位小写十六进制；文件内容必须匹配 | bytes | 否 |
| 引用用途 | `purpose` | 同名 | enum | 多参考图片时是 | `character_identity`/`composition`/`style`；列表顺序定义 `Image 1..N` | — | 否 |
| 渲染状态 | `status` | 运行 JSON | enum | 是 | `prepared`/`queued`/`running`/`succeeded`/`failed`/`timed_out`；未知值当作不可恢复错误 | — | 否 |
| 运行 ID | `run_id` | 文件名+内容 | uuid | 是 | UUID v4 | — | 否 |
| Comfy 任务 ID | `prompt_id` | 运行 JSON | uuid/string | 否 | `queued` 后必填 | — | 否 |
| MiniMax Token | 不得出现 | 只存本地进程环境 | secret string | 是（真实生成时） | `.env` 文件权限必须为 `0600`；日志和错误必须脱敏 | — | **密钥** |

建机前扫描：只有 `ENT-RenderJob.status` 是多态生命周期字段，必须建机。`watermark` 是布尔配置；`ENT-VideoArtifact` 由 `RenderJob.succeeded` 投影产生，无独立状态机。

## 10. 权限与角色

| 角色 \ 操作 | 排队 `API-001` | 监控 `API-002` | 历史 `API-003` | 下载 `API-004` | 节点探测 `API-005` | 密钥探测 `API-006` | 上传引用图 `API-REF-001` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `ROLE-Operator` (Wph 本机账户) | ✓（需付费门） | ✓ | ✓ | ✓ | ✓ | ✓ | ✓（需资产校验） |

无其他角色和行级可见性。本工具无入站 API 鉴权；安全依赖 macOS 账户文件权限、`.env` 权限和 ComfyUI loopback 绑定。一旦需要 LAN/多用户，必须新增鉴权设计，不得复用本矩阵。

## 11. 状态机

```mermaid
stateDiagram-v2
  [*] --> prepared : 脚本校验通过(CLI) [schema_valid]
  prepared --> failed : 前置探测失败(CLI) [probe_failed]
  prepared --> queued : 提交成功(CLI) [http_2xx and prompt_id_present]
  prepared --> failed : 提交被拒(CLI) [http_error or node_errors_present]
  queued --> running : 开始执行(ComfyUI) [event_prompt_id_matches]
  queued --> failed : 队列失败(ComfyUI) [error_prompt_id_matches]
  queued --> timed_out : 等待超时(CLI) [now_gte_deadline and no_terminal_result]
  running --> succeeded : 输出就绪(ComfyUI) [video_output_present]
  running --> failed : 执行失败(ComfyUI/H3) [execution_error_present]
  running --> timed_out : 执行超时(CLI) [now_gte_deadline and no_terminal_result]
  succeeded --> [*]
  failed --> [*]
  timed_out --> [*]
```

迁移表与状态图 1:1（纯终态 `→[*]` 不列）：

| 源 → 目标 | 事件 | 守卫(纯布尔) | 动作(副作用) | 谁触发 | 接口/事件 |
| --- | --- | --- | --- | --- | --- |
| [*] → prepared | 脚本校验通过 | `schema_valid` | 生成 `run_id`，原子写入初始记录 | CLI | 内部 `script.validate`（`REQ-002`） |
| prepared → failed | 前置探测失败 | `node_contract_incompatible ∨ credential_not_configured ∨ endpoint_not_approved` | 记录脱敏错误，在付费门前停止 | CLI | `API-005` + `API-006` |
| prepared → queued | 提交成功 | `http_2xx ∧ prompt_id_present ∧ node_errors_empty` | 持久化 `prompt_id`、记事件 | CLI | `API-001` |
| prepared → failed | 提交被拒 | `http_error ∨ node_errors_present ∨ prompt_id_missing` | 记录脱敏错误，不自动重试 | CLI | `API-001` |
| queued → running | 开始执行 | `event_prompt_id_matches` | 记录开始时间 | ComfyUI | `API-002(event=execution_start)` |
| queued → failed | 队列失败 | `error_prompt_id_matches` | 记录脱敏错误 | ComfyUI | `API-002(event=execution_error)` |
| queued → timed_out | 等待超时 | `now_gte_deadline ∧ no_terminal_result` | 保留 `prompt_id`，提示人工恢复查询 | CLI | 内部 `render.timeout` |
| running → succeeded | 输出就绪 | `video_output_present` | 调 `API-004`，原子存 MP4，记成功事件 | ComfyUI | `API-002(event=executing,node=null)` + `API-003` |
| running → failed | 执行失败 | `execution_error_present` | 记录脱敏错误和节点 | ComfyUI/H3 | `API-002(event=execution_error)` + `API-003` |
| running → timed_out | 执行超时 | `now_gte_deadline ∧ no_terminal_result` | 保留 `prompt_id`，提示任务可能仍在远程运行 | CLI | 内部 `render.timeout` |

`render.timeout` 不取消 H3 远程任务，因此禁止自动重提交；恢复必须使用已存 `prompt_id` 查询。

## 12. 关键流程时序

```mermaid
sequenceDiagram
  autonumber
  actor User as Wph
  participant Codex
  participant CLI as video-flow CLI
  participant Comfy as Local ComfyUI
  participant H3 as metaso MiniMax H3 API
  User->>Codex: 提供创意 (REQ-001)
  Codex->>CLI: 写入 script.yaml (REQ-001)
  User->>CLI: validate script.yaml (REQ-002)
    CLI->>CLI: JSON Schema 校验
  alt 脚本无效
    CLI-->>User: 字段路径+错误，不发网
  else 脚本有效
    CLI->>CLI: 校验图片相对路径、类型与 SHA-256 (REQ-REF-001)
    CLI->>Comfy: 检查节点 (API-005)
    CLI->>Comfy: 密钥守卫，只读已配置布尔值 (API-006, REQ-007)
    CLI-->>User: 展示 prompt/规格/成本风险 (REQ-006)
    alt 用户未确认付费门
      CLI-->>User: 停止，不创建任务
    else 用户确认
      opt 图生视频或多参考图片
        CLI->>Comfy: 上传已校验图片 (API-REF-001)
        Comfy-->>CLI: input 文件名与 subfolder
      end
      CLI->>Comfy: 提交 API-format workflow (API-001)
      Comfy->>H3: 图片上传为 mm_file URI (MiniMax /v1/files/upload)
      Comfy->>H3: 携带 first_frame/last_frame/reference_image role 异步创建视频任务 (MiniMax /v2/video_generation)
      loop 直到终态或 1800s
        Comfy->>H3: 查询任务 (MiniMax /v2/query/video_generation/{task_id})
        H3-->>Comfy: 状态/视频 URL
        Comfy-->>CLI: 执行事件 (API-002)
      end
      alt 生成成功
        CLI->>Comfy: 查历史输出 (API-003)
        CLI->>Comfy: 下载 MP4 (API-004)
        CLI-->>User: 输出路径 + run_id
      else 失败或超时
        CLI->>Comfy: 查历史补偿 (API-003)
        CLI-->>User: 脱敏错误 + run_id，禁止自动重提交
      end
    end
  end
```

## 13. 页面与跳转地图

N/A — 首版是纯 CLI 个人工具，无前端页面或路由。

## 14. 错误处理与错误码

CLI 以非零退出码表示失败；`--json` 模式必须输出 RFC 9457 兼容的 `application/problem+json` 对象。由于无产品入站 HTTP，表中 HTTP 列表示上游 HTTP 映射，本地前置错误为 N/A。

| 错误码(type) | HTTP | 退出码 | 语义 | CLI 处理 |
| --- | --- | --- | --- | --- |
| `/errors/script-invalid` | N/A | 2 | YAML 或 Schema 无效 | 显示字段路径，不发网 |
| `/errors/cost-confirmation-required` | N/A | 3 | 未通过付费门 | 显示最终 prompt 与规格后停止 |
| `/errors/secret-missing` | N/A | 4 | ComfyUI 进程未配置 Token | 提示配置 `.env`，不回显值 |
| `/errors/comfy-unreachable` | 连接失败 | 10 | 本地 ComfyUI 不可达 | 运行 probe 诊断，不提交 |
| `/errors/node-incompatible` | 200 | 11 | 所需节点缺失或契约不兼容 | 显示缺失项与锁定版本 |
| `/errors/queue-rejected` | 400/5xx | 12 | ComfyUI 拒绝工作流 | 记录脱敏 `node_errors`，不自动重试 |
| `/errors/render-failed` | 200 后异步失败 | 20 | H3/节点执行失败 | 保留 `prompt_id`，提示账户/请求错误 |
| `/errors/render-timeout` | N/A | 21 | 1800s 未获得终态 | 保留 `prompt_id`，禁止自动重提交 |
| `/errors/output-missing` | 200 | 22 | 任务成功但无可下载视频 | 保留历史元数据供排障 |
| `/errors/reference-invalid` | N/A | 23 | 图片路径、类型、SHA-256 或模式组合无效 | 指向资产序号/字段；不上传、不提交 |
| `/errors/reference-upload-failed` | 连接/4xx/5xx | 24 | 本地 ComfyUI 拒绝或未返回图片 input 引用 | 不调 `API-001`，保留 run_id |

排障关联：CLI 在网络操作前生成 `run_id`，作为日志、Problem Details `instance=/runs/{run_id}`、运行 JSON 和用户报障短码的统一关联 ID。日志必须通过结构化字段 allowlist 写入，不得打印 headers、`.env` 或 Key 节点完整输入。

## 15. 非功能需求

| 维度 | 场景 | 目标 |
| --- | --- | --- |
| 延迟 | 不含外部生成的 `validate` P99 | < 1s（单文件 < 10KB，依规模画像） |
| 延迟 | `API-005` 本地探测 | < 5s；超时在付费门前失败 |
| 容量 | 付费生成并发 | 全局最多 1 个；符合峰值并发 1 的规模假设 |
| 超时 | 单次远程生成 | 最多等待 1800s，与上游节点硬上限一致 |
| 安全 | ComfyUI 监听 | 必须为 `127.0.0.1`；任何 `0.0.0.0`/LAN 配置在 MVP 中必须拒绝 |
| 成本 | 真实 H3 请求 | 每次只能由显式付费门触发；测试套件 0 次真实请求 |
| 数据增长 | 运行记录和 MP4 | 超过 100 次或 10GB 时 CLI 警告，不自动删除用户文件 |
| 兼容性 | macOS Apple Silicon | Python 3.12；首个已验证 ComfyUI 基线为 v0.30.0，升级需重跑节点契约探测 |

## 16. 并发与一致性

- 事务边界：运行 JSON 以临时文件 + 原子 rename 更新；MP4 以 `.part` 下载，完成后 rename。
- 并发控制：`.runtime/render.lock` 使付费任务全局单实例；锁内写 PID/run_id/启动时间，只允许在 PID 不存在后由人工确认清理陈旧锁。

| 竞态场景 | 参与方 | 期望结果 | 依据(约束/守卫) |
| --- | --- | --- | --- |
| 两个 CLI 同时 render | render × 2 | 先到持锁；后到退出且不提交 | 全局 `render.lock`，见并发 1 的规模假设 |
| 提交成功但 CLI 在写 `prompt_id` 前崩溃 | CLI / ComfyUI | 不自动重提交；输出 `run_id`并指导查 queue/history | `API-001` 无幂等键，付费优先防重 |
| WebSocket 断线与任务完成同时发生 | `API-002` / `API-003` | 以 history 终态为准，只下载一次 | `prompt_id` + 输出路径存在性检查 |
| 两次运行使用同一 `output_name` | run A / run B | 各自保存在独立 `runs/{run_id}/`，不覆盖 | `run_id` 目录唯一 |

一致性承诺：本地 run record 在每次已知迁移后必须立即可读；WebSocket 是加速通道，ComfyUI history 是终态恢复依据。异步 H3 查询由上游节点执行；本 CLI 对提交采用 at-most-once 自动行为，禁止自动重试非幂等 POST。

## 17. 依赖与外部系统 / SLA

| 依赖 | 用途 | SLA | 超时/重试 | 失败影响 | 降级 |
| --- | --- | --- | --- | --- | --- |
| ComfyUI v0.30.0 初始锁定 | 本地工作流和队列 | 本地进程，无外部 SLA | 探测 5s；不自动重启 | 无法提交 | 在付费门前失败并指向 `RB-001` |
| MiniMax H3 自定义节点 `0d1c72b` + 本分支密钥补丁 | 组装 H3 请求、轮询和下载 | 上游无承诺 | 节点内创建 600s；查询 120s；总计 1800s；不重试创建 | 生成失败 | 保留记录，不自动改走直连 API |
| metaso MiniMax H3 兼容 API | 远程付费推理 | SLA/配额未公开承诺 | 由上游节点按上述预算执行；创建不自动重试 | 可能已扣费但本地未获取结果 | 按 `prompt_id`/H3 task 日志人工查询，禁止盲目重提 |
| Python 3.12 + uv | CLI 环境与锁定 | 本地工具 | 安装失败显式退出 | CLI 不可用 | 使用 `uv.lock` 重建，不修改系统 Python |

内部任务：本 CLI 无 cron 或独立 worker，但状态机中的前台截止任务仍按同一名称登记。

| 任务 | 触发 | 批量/互斥 | 超时 | 失败策略 | 对应告警 |
| --- | --- | --- | --- | --- | --- |
| `render.timeout` | 每次 render 的单调时钟达到 1800s | 单 run；受全局 `render.lock` 互斥 | 到点即迁移 `timed_out` | 保留 `prompt_id`；后续 status 命令通过 `API-003` 补查；禁止自动重提 | 连续 3 次失败/超时 → `RB-003` |

ComfyUI 节点自身的 H3 轮询属外部依赖实现，不是本 CLI 的独立 worker。

兼容基线说明：2026-08-21 查得 ComfyUI 官方标签已到 v0.33.3，但上游节点 README 明确记录测试于 v0.30.0，且其 `requires-comfyui >=1.0.0` 与官方标签不一致。MVP 必须先锁 v0.30.0 建立绿色基线，再把 v0.33.3 列为独立升级探针，不得在首次付费冒烟中同时验证版本升级。

## 18. ADR 决策记录

- **`ADR-001` 以上游历史为 Git 基线** — Status: Accepted
  - Context：项目必须基于指定节点仓库，同时需要本地 CLI 和安全补丁。
  - Decision：当前仓库追踪 `upstream/main`，开发分支为 `codex/mvp-t2v`；不在未经用户授权时 push。
  - Alternatives：只读 submodule（被否：无法安全修改 Key 节点）；重写节点（被否：重复上游实现）。
  - Consequences：可合并上游，但必须对密钥补丁保持回归测试。
- **`ADR-002` 使用项目本地无头 ComfyUI** — Status: Accepted
  - Context：Codex/CLI 需要可重建的本地 API，且无需桌面端人工操作。
  - Decision：ComfyUI 安装在 `.runtime/`，只绑定 `127.0.0.1:8188`，运行时不入 Git。
  - Alternatives：ComfyUI Desktop（被否：Beta 且需图形初始化）；直连 H3（被否：违背 ComfyUI 编排目标）。
  - Consequences：首次需下载 PyTorch/ComfyUI 依赖；不需要本地 H3 模型。
- **`ADR-003` Codex 是内容生成器** — Status: Accepted
  - Context：用户没有购买额外 OpenAI API。
  - Decision：Codex 在开发会话中生成 YAML；CLI 不包含 LLM 客户端。
  - Alternatives：CLI 调 OpenAI API（被否：额外密钥与费用）；固定模板自动扩写（被否：内容质量不足）。
  - Consequences：内容生成不可脱离 Codex 会话全自动运行，但脚本是可编辑、可版本化的。
- **`ADR-004` ComfyUI 进程环境优先解析密钥** — Status: Accepted
  - Context：上游 Key 节点把 token 作为工作流输入，可能进入 prompt history。
  - Decision：当 `MINIMAX_H3_TOKEN`/`MINIMAX_H3_BASE_URL` 存在时必须优先于节点输入；CLI 模板 token 恒为空；异常只报“缺失”不回显。无环境变量时保留上游 UI 用法，但 CLI 路径不允许 UI token。
  - Alternatives：CLI 每次注入 token（被否：进入工作流/历史）；macOS Keychain（首版被否：增加平台适配，可作后续加固）。
  - Consequences：需对 Key 解析优先级和日志脱敏写测试；`.env` 仍是本地敏感文件。
- **`ADR-005` MVP 只生成一个文本驱动短片** — Status: Accepted
  - Context：需先以最小付费范围验证完整闭环。
  - Decision：一份脚本对应一次 5–15s 文生视频请求和一个 MP4。
  - Alternatives：多镜头批量（被否：费用/状态管理扩大）；首尾帧（被否：超出首个纵向切片）。
  - Consequences：不引入 FFmpeg 或素材上传契约。
- **`ADR-006` 已批准图片使用 Tensor 节点而非把 data URI 塞进 prompt history** — Status: Accepted
  - Context：H3 URL 节点可接受 data URI，但会把完整图片 base64 写进 ComfyUI prompt/history；只在提示词描述图片又不能证明服务实际收到素材。
  - Decision：本地图片先通过 `API-REF-001` 进入 ComfyUI input，再由 `LoadImage` 连到 Tensor I2V/R2V 节点；节点上传到 MiniMax `/v1/files/upload` 并把 `mm_file://{file_id}` 作为带 role 的 content 项提交。schema v1 文生视频保持兼容，v2 承载图片模式。
  - Alternatives：URL 节点+data URI（被否：历史膨胀和隐私复制）；公开 URL（被否：需要额外托管）；只在 prompt 写“参考图”（被否：没有机器证据且 API 未收到图片）。
  - Consequences：适配器新增一次无费用的本地图片上传；真实付费前必须对 `API-REF-001` 和模式对应节点做探测。

## 19. 验收 / 测试

```gherkin
场景: Codex 生成可校验脚本 (REQ-001)
  Given 用户提供一个单镜头创意
  When Codex 写入 projects/demo/script.yaml
  Then 文件字段完整并符合 contracts/video-script.schema.json

场景: 无效时长在发网前被拒 (REQ-002)
  Given duration_seconds 为 16 的脚本
  When 运行 validate
  Then 退出码为 2 且错误指向 duration_seconds
  And fake ComfyUI 收到 0 个请求

场景: 本地 ComfyUI 接收文生视频工作流 (REQ-003)
  Given API-005 返回所需节点且脚本有效
  And API-006 返回 configured=true 与已批准端点
  And 用户已通过付费门
  When 运行 render
  Then API-001 只收到 1 份 API-format 工作流
  And Key 节点中不含 Token

场景: 成功任务下载并归档 (REQ-004)
  Given fake ComfyUI 依次返回 queued running succeeded 和一个 MP4
  When 运行 render
  Then outputs 中存在非空 MP4
  And run JSON 状态为 succeeded 且包含 prompt_id 与本地路径

场景: 可从锁定基线重建本地运行时 (REQ-005)
  Given 干净的 Apple Silicon macOS 环境和本仓库
  When 执行有记录的 setup 命令
  Then uv sync 成功且 ComfyUI 加载 MiniMaxH3KeyNode 与 MiniMaxH3TextToVideoNode
  And API-005 契约探测通过

场景: 未确认费用不得提交 (REQ-006)
  Given 脚本有效且 ComfyUI 可达
  When 用户拒绝或未提供付费确认
  Then 退出码为 3 且 API-001 调用次数为 0

场景: 密钥不进入工作流或 Git (REQ-007)
  Given 环境中有一个测试 Token
  When 调用 API-006、构建工作流、写运行记录并扫描受跟踪文件
  Then API-006 只返回 configured=true 而不含 Token 特征
  And 测试 Token 在工作流、运行记录和受跟踪文件中的出现次数均为 0

场景: WebSocket 断线后从 history 恢复 (REQ-004)
  Given API-001 已返回 prompt_id 且 API-002 断开
  When API-003 返回成功输出
  Then CLI 不再调 API-001 并下载一次 MP4

场景: 远程超时不自动重复扣费 (REQ-003 / REQ-004 / REQ-006)
  Given 一个已排队但 1800s 无终态的 prompt_id
  When render 超时
  Then run JSON 状态为 timed_out 且保留 prompt_id
  And API-001 调用次数仍为 1

场景: 首帧图片真实进入 I2V 节点 (REQ-REF-001 / REQ-REF-002 / REQ-REF-004)
  Given schema v2 指向一张哈希匹配的已批准 PNG
  When 运行无费用 fake 集成测试
  Then API-REF-001 收到图片字节恰好一次
  And API-001 的图包含 LoadImage 到 MiniMaxH3FirstLastFrameNode.first_frame 的连线
  And Key 节点 Token 为空

场景: 多参考图片顺序与 H3 role 不被提示词替代 (REQ-REF-003 / REQ-REF-004)
  Given schema v2 按顺序声明角色图和构图图
  When 构建并执行无费用请求捕获测试
  Then 两张图片分别连接到 reference_images.image_0 与 image_1
  And 节点产生两个 role=reference_image 的 content 项
  And create payload 中包含对应 mm_file URI

场景: 篡改或越界引用在付费门前失败 (REQ-REF-001)
  Given 图片 SHA-256 不匹配或 path 含 ..
  When 运行 validate 或 render
  Then 返回 /errors/reference-invalid
  And API-REF-001 与 API-001 调用次数均为 0
```

测试策略：单元测试覆盖 Schema、状态迁移、密钥优先级、工作流构建和原子存储；集成测试使用本地 fake HTTP/WebSocket ComfyUI；契约测试对真实 `API-005` 执行无费用节点探测；E2E 只有一次经用户确认的 5s/768P 付费冒烟。

## 20. 埋点 / 分析事件

所有事件只写入本地运行 JSON/测试证据，不发送遥测。

| 事件(ID=事件名) | 触发时机 | 关键属性 | 对应指标 |
| --- | --- | --- | --- |
| `EVT:script_validated` | 脚本首次校验通过 | project_id, schema_version | 脚本首次校验通过率 |
| `EVT:script_validation_failed` | 脚本首次校验失败 | project_id, error_path（不含原始内容） | 脚本首次校验通过率 |
| `EVT:render_succeeded` | MP4 原子落盘 | run_id, duration_seconds, resolution, elapsed_seconds | 端到端完成 |
| `EVT:render_failed` | 渲染进入 failed/timed_out | run_id, stable_error_type, status | 端到端完成 |
| `EVT:secret_guard_passed` | 密钥扫描通过 | run_id, scanned_file_count | 密钥零入库 |
| `EVT:secret_guard_failed` | 密钥扫描发现命中 | run_id, file_path（不含密钥） | 密钥零入库 |

## 21. 可观测性 (SLI/SLO/告警)

| SLI | SLO | 告警阈值 | 对应 Runbook |
| --- | --- | --- | --- |
| 付费门前 ComfyUI 探测通过 | 每次付费提交前 100% 通过 | 任一次失败立即停止 | `RB-001` |
| 密钥守卫测试 | 发布前 100% 通过 | 任一次失败禁止发布/付费冒烟 | `RB-002` |
| 已确认真实渲染结果 | 不设外部 SLO（metaso 无 SLA） | 连续 3 次 failed/timed_out 停止新付费尝试 | `RB-003` |

结构化日志与 Problem Details 必须携带 `run_id`（见“错误处理与错误码”）；日志不记 prompt 全文、Authorization headers 或 Token。

## 22. 运维 Runbook

- **`RB-001` ComfyUI 探测失败**：owner=Wph；影响=无法安全提交；诊断=查 loopback 端口、进程日志、`API-005` 节点清单和锁定版本；处置=修复运行时或自定义节点后重跑 probe；回滚=切回上一个已验证 ComfyUI 锁定标签；升级=探测 SLO 的 error budget 立即燃尽即停止付费请求并向用户报告；恢复验证=`API-005` 在两次独立启动后均通过。
- **`RB-002` 密钥守卫失败**：owner=Wph；影响=Token 可能泄漏；诊断=只查命中文件路径和 Git 历史，不回显密钥；处置=立即停止运行、在服务商侧轮换 Token、移除受跟踪副本；回滚=回到泄漏前提交，但不把 Git 回滚当作 Token 轮换替代；升级=安全 SLO error budget 零容忍，一次命中即按泄漏处理；恢复验证=新 Token 只在本地环境中，守卫测试 100% 通过。
- **`RB-003` 连续真实渲染失败**：owner=Wph；影响=可能继续产生费用但无产物；诊断=用 run_id/prompt_id 查 Comfy history、节点脱敏错误、账户余额和服务状态；处置=停止自动尝试，先做无费用 probe，仅在确定原因后再由用户确认一次；回滚=回到上一个已验证的节点/工作流版本；升级=连续 3 次失败视为观测 error budget 燃尽并禁止新任务；恢复验证=无费用契约测试通过，且下一次单个经确认冒烟成功。

## 23. 发布: Feature Flag / 灰度 / 回滚

N/A — 项目画像为个人本地工具，无对外用户、生产流量、Feature Flag 或灰度环。付费门是每次运行的安全守卫（见 `REQ-006`），不是发布开关。本地交付依“里程碑”的 mock 验证→无费用契约探测→一次经批准的 live smoke→Git tag 进行；应用回滚为切回上一个已验证 tag，数据层回滚 N/A（无数库/schema 迁移，且不自动删除用户 YAML/JSON/MP4）。

## 24. 契约同步与防漂移机制

- “数据字典”是字段语义的唯一权威；`contracts/video-script.schema.json` 是入仓的可执行投影。Python 类型/校验器必须读取 Schema 或由它生成，禁止再手写一份枚举。
- CI/本地 verify 必须校验 Schema 自身、有效/无效 fixture，并扫描工作流节点输入与 `API-005` 实际契约。
- ComfyUI API-format 模板必须由一个按 `generation_mode` 分派的构建器填充脚本字段，测试以快照锁定 class_type、`LoadImage` 连线、引用顺序和输入映射；禁止在 CLI 多处修改原始 JSON。
- `REQ-REF-004` 的无费用请求捕获必须覆盖两层：CLI→ComfyUI 的 `/prompt` 图，以及自定义节点→H3 的 `/v2/video_generation` content role；任何一层只靠文档或 prompt 文本都不得验收。
- 上游节点或 ComfyUI 升级的 PR 必须先跑无费用 `API-005` 契约探测，不得用付费生成作为首个兼容检查。

## 25. 迁移 / 数据回填

N/A — 新的个人工具，无数据库、存量脚本或 schema 迁移。

## 26. 里程碑

1. M1 设计冻结：`DESIGN.md` 被用户批准，lint 和语义清单通过。
2. M2 无费用垂直切片：脚本校验、fake ComfyUI、状态归档、密钥守卫测试通过。
3. M3 本地运行时：锁定 ComfyUI 安装、节点加载、`API-005` 无费用探测通过。
4. M4 付费冒烟：用户配置 Token 并批准最终 prompt/规格后，一个 5s/768P MP4 生成与归档成功。
5. M5 交付：完成代码评审、README、验收证据和本地 Git tag。

## 27. 上线后度量与复盘

完成首个 live smoke 后必须回写“成功指标”的三项实际值，记录生成时长、下载大小、服务错误和人工重工。若发生意外重复扣费或 Token 泄漏，必须停止新任务并做无责复盘，行动项写入 `WORK_ITEMS.md`。

## 28. 风险与开放问题

| 类型 | 描述 | 负责人 | 何时需拍板 |
| --- | --- | --- | --- |
| 已解决 | `ADR-004` 和“总体架构”中 Python/API、数据、AI 安全、安全隐私、本地部署的项目级临时规范已于 2026-08-21 获用户批准 | Wph | 已拍板 |
| 阻塞 | 本机尚未安装 ComfyUI；需下载较大的 PyTorch/运行时依赖 | Wph/Codex | M3 |
| 阻塞 | 真实 metaso Token/余额未验证；不得在设计或自动测试中索要或使用 | Wph | M4 付费冒烟前 |
| 兼容风险 | 节点 README 的 ComfyUI v0.30.0 与 `requires-comfyui >=1.0.0` 矛盾；必须以真实节点加载/`API-005` 为证据 | Codex | M3 |
| 外部风险 | metaso 的 SLA、任务失败是否扣费、返回格式边界未有可机械验证的官方契约 | Wph/Codex | M4 前先用无费用账户/文档检查，仍不确定则只做一次冒烟 |
| 内容风险 | 提示词可包含个人信息、受限内容或他人权利素材；MVP 无自动内容审核 | Wph | 每次付费门由用户检查最终 prompt |
| 隐私风险 | 参考图片会上传给 metaso/MiniMax；付费门必须展示相对路径、SHA-256 前缀、用途和顺序，用户批准即表示确认有权上传 | Wph | 每次含引用素材的付费提交前 |
| 后续范围 | 上游 R2V 支持最多 3 个参考视频和 3 段音频、各自总时长 15s；v0.3 尚未实现本地载入/上传与时长探测 | Wph/Codex | 图片纵向切片通过后进入下一工作项 |
| 安全风险 | `.env` 是明文本地密钥；macOS Keychain 加固未纳入 MVP | Wph | 首个成功冒烟后评估 |
