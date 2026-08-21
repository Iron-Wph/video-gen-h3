# MiniMax H3 单镜头工作项

> 设计基线：`DESIGN.md` v0.2（已批准）。远程 Issue 系统未配置，因此本文档是当前任务与证据的事实源。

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
  - `pytest -m integration` 最终 → `11 passed`；当阶段完整套件 → `29 passed`，全部使用本机临时 HTTP/WebSocket 服务。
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
  - 审查修复后的完整测试 → `40 passed`；启动日志无节点导入错误（仅记录可选 Triton 不可用）。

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
  - 文档所列格式、lint 与完整测试命令均通过（审查后 `40 passed`）；未声称已完成付费验证。

## 固定基线审查闭环

- 基线：`upstream/main`（`0d1c72b1d80a54237b40adb111ae74d7fe38f4b4`）；规格源：`DESIGN.md`、`WORK_ITEMS.md`。
- 已修复：ComfyUI 元数据版本矛盾、真实 `SaveVideo` history 键、全局付费互斥锁、H3 origin 白名单、`.env` 0600 守卫、超时 status 恢复、稳定错误码与 run_id、HTTP 硬截止/只读重试、`EVT:*` 运行事件和本地数据增长警告。
- 仍为判断性重构建议：集中节点契约常量、拆分 CLI handler、为输出引用增加值对象、把脚本规范化序列化移入 `VideoScript`；这些不阻塞 MVP 安全门。
- 复验：`ruff` 全绿；完整测试 `40 passed`，其中本地 HTTP/WebSocket 集成测试 `11 passed`；真实 ComfyUI probe 无费用通过。

## WI-006 — 一次付费 live smoke

- 状态：阻塞（需用户配置 metaso Token/余额，并批准最终 prompt 与一次费用）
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
