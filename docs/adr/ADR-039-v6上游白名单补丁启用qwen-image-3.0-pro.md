# ADR-039: v6 上游白名单补丁启用 qwen-image-3.0-pro

- 状态: 已接受（2026-12-14）
- 决策者: 龚成
- 相关: ADR-032（agent 设置与供应商档案）、ADR-038（千问配图后端接通与契约可用性标注调整）、AGENTS.md 规则4（上游只读）

## 背景

pptmaster v6 引擎的生图后端 `lib/ppt-master-v6/skills/ppt-master/scripts/image_backends/backend_qwen.py` 把模型白名单写死为 `SUPPORTED_MODELS = {DEFAULT_MODEL}`，仅放行 `qwen-image-2.0-pro`。`_validate_model` 对不在白名单内的模型名一律抛错，因此即便通过 `QWEN_MODEL` 环境变量传 `qwen-image-3.0-pro`，也会被白名单拒绝。

千问AI平台官方文档（text-to-image）确认：
- 生图端点为 DashScope 原生 `https://maas.qianwenaiapi.com/api/v1/services/aigc/multimodal-generation/generation`（非 `compatible-mode/v1`，后者仅文本）。
- 旗舰 `qwen-image-3.0-pro` 支持同步调用，响应格式 `output.choices[].message.content[].image`，尺寸 512~2048、推荐分辨率表与引擎现有 `ASPECT_RATIO_SIZE_MAP` 一致。

2026-12-14 用本仓 key 实测：官方域名与 `cn-beijing` 域名下，`qwen-image-2.0-pro` 与 `qwen-image-3.0-pro` 均 200、7~8 秒出图。即 3.0-pro 在服务侧可用、且与引擎请求/解析格式兼容。

## 决策

采用**本地补丁 commit**（非 fork 上游）启用 3.0-pro：

1. 在 v6 submodule 上建分支 `patch/qwen-image-3.0-pro`，将白名单改为
   `SUPPORTED_MODELS = {DEFAULT_MODEL, "qwen-image-3.0-pro"}`，**默认模型仍为 2.0-pro 不变**。补丁 commit `d22aa7a0`，基线 tag `v6.11.0`（commit `f2f03da8`）。
2. 选模型不靠改默认值，而由 `qwen_media` 档案的 `const_env` 注入 `QWEN_MODEL=qwen-image-3.0-pro` 完成（ADR-032/038 机制）。
3. 父仓 gitlink 指向补丁 commit，使改动在重建镜像后仍生效。

## 为何偏离规则4、为何不 fork

- 规则4「上游只读」的目的是防止改动被同步覆盖、保持上游一致性。本决策是**知情、受控、可复现**的一次性偏离，用本 ADR + 补丁 commit 显式记录，而非静默编辑。
- 选本地补丁 commit 而非 fork：fork 需在本仓之外维护一份上游镜像并长期合并，成本高；本补丁仅 1 行、语义局部，重贴代价小。`attribution_guard` 的受保护清单不含 `image_backends/backend_qwen.py`，本改动不触发上游一致性红线。

## 后果与维护义务

- 正面：管理员启用 `qwen_media` 档案即用 3.0-pro 旗舰生图，画质/文本渲染优于 2.0-pro；未启用该档案的链路不受影响（默认仍 2.0-pro）。
- 代价与硬性义务：
  1. **每次升级 v6 上游 tag 后，必须把这一行白名单重新贴回**（否则 `QWEN_MODEL=3.0-pro` 会被 `_validate_model` 拒绝、配图失败）。
  2. 补丁 commit 仅存于本机 submodule，未推送上游；他人 clone 后 `submodule update` 取不到该 commit，需一并推送补丁分支或改走 fork。
  3. 部署需重建镜像才会带上 gitlink 新指向。
- 回滚：`git -C lib/ppt-master-v6 checkout v6.11.0`（退回 `f2f03da8`）并从 `qwen_media.const_env` 移除 `QWEN_MODEL`，即恢复"仅 2.0-pro"。

## 验证

- 12-14 实测：服务侧 3.0-pro 200 出图（见变更记录）。
- 待办：dev 端到端跑一次带配图生成，确认 3.0-pro 图真进 pptx。

## 更新（2026-12-23，升级 v8.0.2）：补丁已在上游吸收、移除

上游 ppt-master 升到 v8.0.2 后，`backend_qwen.py` 白名单已由上游原生吸收：
`MODEL_PROFILES` 已含 `qwen-image-3.0-pro`、`SUPPORTED_MODELS = set(MODEL_PROFILES)`，
活体实测 `_validate_model("qwen-image-3.0-pro")` 原样通过。故本 ADR 的本地补丁
`d22aa7a0` 不再需要，父仓 gitlink 改指上游公开 commit `55c6df11`（v8.0.2），
"每次升级须重贴""补丁分支未推送"两项维护义务随之解除。默认模型现由上游定为
`qwen-image-3.0`，本仓仍靠 `qwen_media` 档案 `const_env` 注入 `QWEN_MODEL=qwen-image-3.0-pro`
选模型，行为不变。旧分支 `patch/qwen-image-3.0-pro` 可删除。
状态：本偏离已在上游吸收、补丁移除。
