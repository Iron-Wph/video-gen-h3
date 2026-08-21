# Codex 多镜头视频制作工作流

这套流程把 Codex 当作“导演兼制片台”，把 CLI 当作“场记与安全闸门”，把 ComfyUI 当作“本地排队器”，把 MiniMax H3 当作“远程摄影棚”。Codex 可以自主完成剧本、节拍、分镜和提示词，但不能替你批准关键帧，也不能替你批准任何一次付费生成。

```text
创意
  → 剧本 / beat / pivot / continuity bible
  → 角色图、场景图、逐镜头关键帧
  → 人工批准当前素材哈希
  → 每次只批准一个 shot_id 的视频费用
  → QC 当前镜头；不自动推进
  → 全部镜头成功后，本地 PyAV 硬切成片
  → 保存项目模板供下次复用
```

Codex 桌面任务本身完成内容设计，不需要额外购买 OpenAI API。只有带 `--confirm-cost` 的真实 `project render-shot` 会通过本地 ComfyUI 提交一个 H3 视频任务；`validate`、`next`、`status`、模板和 `assemble` 都不会创建 H3 任务。

## 1. 交给 Codex 的完整提示词

把下面整段复制到一个新的 Codex 任务，再替换最后的创意、时长和画幅：

```text
请使用 cinematic-director Skill 和本仓库已批准的 DESIGN.md，作为我的本地视频导演与工作流编排器。
不要调用 OpenAI API；不要把 MINIMAX_H3_TOKEN 写入聊天、YAML、工作流、日志或 Git。

工作顺序必须是：
1. 剧本与导演方案；
2. 角色/场景参考图；
3. 逐镜头关键帧或分镜图；
4. 我逐项批准素材；
5. 我逐镜头批准视频费用；
6. 全部成功后本地拼接。

阶段 A：只做剧本和分镜，不生成图片或视频。
- 从创意提炼 literal event、dramatic question、可拍摄的 visual thesis。
- 先写 beat sheet，再按叙事压力发生变化的 pivot 拆镜；禁止按每 15 秒机械切块。
- 每个镜头必须有 story_function、cut/generation 时长、景别、角度、一个 primary_action、
  一个 camera_behavior、start_state、end_state、转场动机和连续性锚点。
- generation_duration_seconds 必须为 5–15 秒；所有 cut 时长之和与目标时长误差不超过 1 秒。
- 同一镜头只允许一个主要主体动作、一个主要镜头行为和一个清晰终态。
- 给有脸角色写一条固定 identity string；在 continuity bible 中锁定脸、服装、道具、光向、
  空间方向、天气/湿润度等会跨镜头漂移的状态。
- 先把导演方案写入项目目录的 director-plan.md，并展示 beat/shot 表。然后停止，等待我批准方案。

阶段 B：只有我批准阶段 A 后，才生成或整理角色图、场景图和逐镜头关键帧。
- 有可辨认人脸的镜头必须使用 first_last_frame 或 reference_to_video，并绑定已批准关键帧；
  只有无可辨认人脸且无参考素材的镜头才能使用 text_to_video。
- 角色/服装/场景连续性风险高时，每个镜头都准备关键帧；动作有明确终点时优先考虑首尾帧。
- 生成图片后用绝对路径展示给我，不得自行批准。等待我明确批准具体 asset_id。
- 我批准后才计算当前文件 SHA-256，写入 project.yaml，并运行 asset approve --confirm。

阶段 C：物化并检查项目，但不付费。
- 按 contracts/video-project.schema.json 写 project.yaml，运行 project validate。
- 每次只物化一个镜头；运行 project next，展示候选 shot_id、prompt、引用素材顺序、
  时长、分辨率、关键帧哈希和成本风险。
- 此阶段禁止 --confirm-cost，禁止任何真实 H3 创建请求，然后停止等待我批准当前镜头。

阶段 D：只有当我明确说“批准生成 <shot_id>”时，才允许执行一次：
project render-shot <project.yaml> <shot_id> --confirm-cost
- 这次授权只属于该 shot_id 的一次提交，不能用于下一个镜头，不能 batch，不能自动重试。
- 成功、失败或超时后都先报告 run_id、prompt_id、产物和 QC；不得自动生成下一镜头。
- timed_out 先用 status --recover 查询 history，禁止盲目重提。

阶段 E：所有镜头成功后，先运行 project status；只有 ready_to_assemble 才运行 assemble。
拼接必须完全本地执行，输出 H.264/AAC MP4 和 manifest，不得调用 ComfyUI 或 H3。

阶段 F：我确认项目值得复用时，再保存 template。模板不得包含 approvals、runs、outputs、
assembly、.env 或 Token；新实例必须重新批准素材和每个镜头费用。

每个阶段报告：使用的 Skill、修改文件、执行命令、退出证据、网络/付费请求计数、风险和下一道人工闸门。

我的创意：<填写创意>
目标时长：<例如 30 秒>
画幅：<例如 16:9 或 9:16>
分辨率：<768P 或 2K>
```

这份提示词吸收了 `cinematic-director` 的关键约束：beat 先于 shot、每个 shot 必须有故事功能、blocking 必须写成“开始→动作→终态”、同一剪辑只保留一个主要镜头运动、固定 continuity 字符串必须逐镜头原样复用。项目契约仍以本仓库的 `DESIGN.md` 和 JSON Schema 为最终权威。

## 2. 项目设计与机械校验

仓库提供一个无人物、无素材、可直接校验的三镜头示例：

```bash
uv run --project orchestrator video-flow --json project validate \
  examples/multi-shot-faceless/project.yaml
```

校验会检查：

- `SCnn_SHnn` 镜头 ID 唯一且数组顺序就是最终播放顺序；
- 每个镜头都必须声明可观察的 `beat` 和真正发生变化的 `pivot`；
- 每次生成 5–15 秒，裁剪点不越过生成时长；
- cut 总时长与目标时长误差不超过 1 秒；
- 最后一个镜头以 `end` 结束；
- T2V 镜头无可辨认人脸且不携带引用资产；
- I2V/R2V 的资产类型、槽位、SHA-256 和关键帧绑定一致。

物化单个镜头：

```bash
uv run --project orchestrator video-flow --json project materialize \
  projects/<项目目录>/project.yaml SC01_SH01
```

生成的 `shots/SC01_SH01/script.yaml` 是一次付费任务的完整、确定性投影。相同项目会生成相同内容；如果文件被手工改过，CLI 会拒绝覆盖。
物化脚本带有 `project_shot_id`，不能用通用 `render` 命令提交；只有
`project render-shot` 会在付费前同时复核关键帧批准、镜头顺序和单镜头费用确认。

## 3. 素材和关键帧批准

`project.yaml` 中的本地资产必须写相对路径、类型、purpose 和完整 SHA-256。支持：

| 类型 | 数量/时长 | 用途示例 | 实际 H3 绑定 |
| --- | --- | --- | --- |
| image | 最多 9 张 | `character_identity`、`composition`、`style` | `LoadImage` → `first_frame/last_frame` 或 `reference_images.image_N` → `mm_file://` |
| video | 最多 3 段；单段 2–15s；合计≤15s；23.976–60fps | `motion`、`camera`、`character_action` | `LoadVideo.file` → `reference_videos.video_N` → `role=reference_video` |
| audio | 最多 3 段；单段 2–15s；合计≤15s | `voice`、`sound`、`music`、`timing` | `LoadAudio.audio` → `reference_audios.audio_N` → `role=reference_audio` |

图片由编排器通过本机 `/upload/image` 上传原始字节；视频和音频按哈希复制到当前 run 的 ComfyUI input 隔离目录。自定义节点再上传到 H3 文件接口，并把得到的 `mm_file://` 引用放入生成请求。因此写在 prompt 里的 `Image 1`、`Video 1`、`Audio 1` 不是装饰文本，真实节点连线和请求捕获测试会证明素材进入了对应槽位。三种编号按类型各自从 1 开始，顺序与 YAML 数组一致。

有脸镜头必须先批准当前关键帧内容；对首尾帧模式，这张关键帧必须就是首帧：

```bash
uv run --project orchestrator video-flow asset approve \
  projects/<项目目录>/project.yaml <asset_id> --confirm
```

批准事件绑定 `asset_id + SHA-256`。图片改变后旧批准自动失效；模板实例化也不会继承批准。

## 4. 严格逐镜头执行

先查看下一候选，不会发起网络请求：

```bash
uv run --project orchestrator video-flow --json project next \
  projects/<项目目录>/project.yaml --repo-root .
```

常见镜头状态：

- `needs_keyframe_approval`：先审阅并批准当前哈希；
- `awaiting_approval`：素材已就绪，但当前镜头费用尚未批准；
- `queued/running`：远端任务仍在执行，禁止提交另一个镜头；
- `timed_out`：远端可能仍在运行，必须先恢复查询；
- `failed`：不会自动重试；修复后仍需一次新的明确费用批准；
- `succeeded`：该镜头已有成功产物；全部成功后项目为 `ready_to_assemble`。

只有明确批准当前镜头后才执行：

```bash
uv run --project orchestrator video-flow project render-shot \
  projects/<项目目录>/project.yaml SC01_SH01 \
  --confirm-cost \
  --repo-root .
```

该命令最多对应一个 shot、一个 ComfyUI queue、一个 H3 创建请求。它写入 `EVT:shot_cost_approved`，真正排队后才写 `EVT:render_queued`；两个事件都绑定同一 `run_id/project_id/shot_id`。下一镜头不会自动提交。

查看项目汇总：

```bash
uv run --project orchestrator video-flow --json project status \
  projects/<项目目录>/project.yaml --repo-root .
```

## 5. 本地拼接

全部镜头成功后：

```bash
uv run --project orchestrator video-flow --json assemble \
  projects/<项目目录>/project.yaml --repo-root .
```

拼接器不含 ComfyUI/H3 adapter。它会：

- 选择每个 shot 最新的成功 run，并在开始和发布前各检查一次源 SHA-256；
- 按 `trim_in_seconds` 和 `cut_duration_seconds` 取片；
- 按 project 数组顺序硬切，统一为 24fps H.264 yuv420p + 48kHz AAC；
- 对无音轨源补足等长双声道静音；
- 使用 `.part` 和原子改名发布 MP4、manifest 与 assembly record；
- 在 manifest 中记录源顺序、run_id、源路径/哈希、裁剪点、编码规格和输出哈希。

源文件缺失、哈希变化或裁剪越界时返回 `/errors/assembly-source-invalid`，不会留下最终 MP4。

## 6. 保存和复用工作流

保存已验证项目结构：

```bash
uv run --project orchestrator video-flow template save \
  projects/<项目目录>/project.yaml <template-id> --repo-root .
```

实例化：

```bash
uv run --project orchestrator video-flow template instantiate \
  <template-id> projects/<新项目目录> \
  --project-id <new-project-id> \
  --title "<新标题>" \
  --source-idea "<新创意>" \
  --repo-root .
```

模板采用 allowlist，只复制 `project.yaml` 和其中声明的素材。新项目只改写 `project_id/title/source_idea`，不会复制 `.env`、Token、批准、runs、outputs 或 assembly manifest。

## 7. 零费用验证

单镜头 fake：

```bash
uv run --project orchestrator video-flow project render-shot \
  examples/multi-shot-faceless/project.yaml SC01_SH01 \
  --fake --confirm-cost --repo-root .
```

`--fake` 不连接 ComfyUI 或 H3。完整测试还使用合成图片、视频和音频演练“模板实例化→关键帧批准→两个镜头分别确认→本地成片”，并断言两次 fake queue、真实网络请求 0。

```bash
uv run --project orchestrator pytest \
  -c orchestrator/pyproject.toml orchestrator/tests/test_zero_cost_project_flow.py -q
```

真实费用批准不能从 fake 测试、设计批准或过去的镜头批准中推导；每个真实 `shot_id` 都必须重新由你明确批准。
