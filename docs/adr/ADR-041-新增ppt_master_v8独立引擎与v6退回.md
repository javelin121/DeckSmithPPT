# ADR-041: 新增 ppt_master_v8 独立引擎、ppt_master_v6 退回 v6.11.0（三引擎并存）

- 状态: 已接受（2026-12-23）
- 决策者: 龚成授权、QwenWork 实施
- 相关: ADR-014（submodule 唯一事实源/升级手法）、ADR-015（双引擎策略，本 ADR 是其同款复用）、ADR-031（v6 参数面）、ADR-039（v6 白名单补丁）、AGENTS 规则 2「引擎可插拔」·规则 4「上游只读」·规则 5「选型必记 ADR」

## 背景

2026-12-23 曾把 `ppt_master_v6` 引擎的上游技能就地升到 v8.0.2（提交 `86e1660`）。端到端真跑通过（2 页 + 2 张真实 qwen 配图），但：
1. 用 v8 重出的首页 18 风格样张，经浏览器真渲染对比，龚成判断"不如原 v6 精修样张"（卡片高度不齐、边距偏挤、视觉噪音更大）；
2. v8 把 `svg_to_pptx --quick-generate` 收紧为"需 passing final+canonical 报告"，就地升级会牵动 `ppt_master_v6` 既有行为与历史任务复现性。

结论：不把 v6 引擎骑墙到 v8，而是**沿用 ADR-015 的多引擎隔离套路**——v6 引擎退回 v6.11.0 行为，v8.0.2 另立独立引擎供选用。

## 决策

1. **`ppt_master_v6` 退回原样**：子模块 `lib/ppt-master-v6` gitlink 回到 `d22aa7a0`（= v6.11.0 + ADR-039 qwen 白名单补丁）；引擎 `_deterministic_export` 质量命令还原为 v6 写法 `--quick-generate --json`（撤销就地升级时加的 canonical 参数）。显示名沿用"PPT Master 增强版"。
2. **新增第三个引擎 `ppt_master_v8`**：
   - 新 submodule `lib/ppt-master-v8`，同一上游 `hugohe3/ppt-master.git`，钉 tag **v8.0.2**（`55c6df11`，公开可复现，无需补丁——v8 上游已原生纳入 `qwen-image-3.0-pro`）；
   - 新引擎类 `engine.impl.ppt_master_v8.PptMasterV8Engine`，**从提交版 v6 引擎复制**（含 v8 canonical 导出适配），仅改类名/路径常量/版本字样，**不继承、不复用 v6**，与 v6 各自演化；
   - 契约新增 `$defs.ppt_master_v8`（与 v6 同参数面）、openapi 引擎枚举追加 `ppt_master_v8`、`pyproject` 包列表、契约测试 `LANDING_SHAPES`/`test_skill_version._DECLARED`/取消能力等登记项各加一项；
   - 工厂/能力位/前端参数表单按注册表自动纳入（ADR-015 决策 6），前端类型经 `scripts/generate-types.sh` 再生成。
3. **显示名**：v6=「PPT Master 增强版」、v8=「PPT Master 最新版」（不带内部术语、界面称「生成方式」，守规则 11）。
4. **首页样张维持 v6**：`public/home/engine-pages.json` 不改（龚成偏好现有人工精修样张）。

## 后果

- 正面：用户可按需选 v6 或 v8；v6 历史产物复现不受牵连；v8 新能力（更丰富的作图/图标/数据可视化、canonical 质量门）以独立引擎隔离，验证不过可只回退它。
- 代价：仓库并存三条同上游 submodule（v5 基线、v6、v8）、三份近似引擎代码（有意冗余换解耦）；新增引擎需同步契约/类型/测试登记，本 ADR 已列全。
- 验证：契约+后端测试 413 passed（唯一红为他人未提交 `SettingsTab` WIP，非本次）；`ppt_master_v8` 端到端带图真跑见变更记录同日条目。
- 回滚：删 `lib/ppt-master-v8` 子模块 + `ppt_master_v8` 引擎/契约/登记项，并把 `ppt_master_v6` 恢复为期望状态即可。
