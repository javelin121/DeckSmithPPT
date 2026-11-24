# ADR-037: 草稿编辑器换用 Vditor 所见即所得（弃 @uiw/react-md-editor，并否决 CodeMirror 6 方案）

- 状态: 已采纳（龚成 2026-11-24 选定 Vditor；代码落地与浏览器实测验证随本 ADR 同批进行）
- 日期: 2026-11-24
- 决策者: 龚成
- 相关: ADR-025（拖拽编辑器自研覆盖层选型，另一处编辑器决策，互不影响）、
  AGENTS.md 规则 5（技术栈选型必记 ADR）、规则 11（界面文案用规范书面语）

## 背景

「编辑草稿」页在大文档（draft.md 常 100–140KB）下操作严重卡顿，且一度没有滚动条。只读排查
（2026-11-24，浏览器实测 DOM）定位到三重根因：

1. **主因——编辑器内核本身**。`@uiw/react-md-editor` v4.1.2 并非 CodeMirror，而是
   「一个 `<textarea>` + 一整层透明 markdown 叠层」：无论 `preview` 设成 `edit`/`live`，它都把**全文**
   渲染成 markdown DOM 叠在输入区上做高亮。140KB 草稿实测把容器撑到约 **28000px 高**，
   每敲一键重排整层（O(n)）→ 卡顿；整层高度失控、被抽屉 `overflow:hidden` 裁掉 → 看不见也滚不动。
2. **父组件每键重渲**。`DraftsPanel.tsx`（上千行）曾 `onChange={setDraftText}` 把每个字符灌进父状态。
3. **轮询无谓重渲**。`usePollingJobs` 每 2~15 秒刷新返回新 `jobs` 数组，带着编辑器整篇重渲。

第 2、3 点已用「编辑器自持内容 + `React.memo` + 稳定 `onChange` 写 ref」缓解（与内核无关，本 ADR 沿用）。
龚成进一步要求编辑器做成「所编即所见」的富文本 WYSIWYG：要有顶部工具栏，且表格/引用/代码块要**渲染成
实际块**（参考其截图：Vditor 式工具栏 + 表格网格 + 引用灰块 + 行内码胶囊）。

## 选型经过（含被否决方案）

- **@uiw/react-md-editor**：见上，全文叠层重排，大文档不可用 → 弃。
- **CodeMirror 6（曾实现并实测通过，后否决）**：增量渲染、大文档每键亚毫秒、滚动条正常，
  但 `lang-markdown + HighlightStyle` 只做到**语法着色**——`#`/`**`/`|` 等原始标记仍可见、
  **表格不渲染成网格、无工具栏**，达不到「所编即所见」。要在 CM6 上补齐整块渲染需自写大量装饰层，
  等于重造一个编辑器 → 否决，仅保留其「非受控 + memo + 稳定回调」的防回归集成纪律。
- **TipTap/ProseMirror**：最像 Word，但 markdown↔富文本往返有保真风险、超大文档性能最差 → 不选。
- **Vditor（选定）**：`wysiwyg` 模式直接渲染表格/引用/代码块为可编辑 HTML，自带完整工具栏与
  「编辑/预览/分屏」模式切换，最贴近目标；框架无关、单包引入。

## 决策

**草稿编辑器内核改用 Vditor（wysiwyg 模式）**，承载于既有封装组件
`packages/frontend/src/components/ui/MdEditor.tsx`，对外 API 不变（`{ value, onChange, height, resetToken }`），
调用方 `DraftsPanel` 逻辑不变。

- 依赖：新增 `vditor`；移除 `@uiw/react-md-editor`（本仓仅此一处使用）。
  `react-markdown`/`remark-gfm` 仍由只读预览 `MarkdownView` 使用，保留。
- 集成纪律：
  - **非受控**：Vditor 自持内容；`input` 回调里调用方**只写 ref、不 setState**，打字不触发 React 重渲。
  - 外部程序化替换（切版本 / AI 改写 / 回退）经 `resetToken` 递增触发 `setValue`。
  - 组件 `React.memo` + 调用方稳定 `onChange`，挡住轮询重渲。
  - `cache: { enable: false }`：内容一律以后端草稿为准，禁用 Vditor 的 localStorage 草稿，防串台。
  - Vditor 依赖 `window`，动态 `import('vditor')` 以避 SSR。
- 高度链：`.draft-edit-tabs` 定高 CSS（把抽屉可用高度传到 tabpane）+ Vditor `height:'100%'` +
  `.vditor-content/.vditor-reset` 填充与内部滚动，使编辑区撑满并出原生滚动条。

## 后果

- 正面：有工具栏、表格/引用/代码块所见即所得；中小文档顺滑。
- 代价/约束：
  - 整块渲染天然比纯文本重；**超大文档（全本级）**在 wysiwyg 下仍可能偏重，工具栏「编辑模式」可切
    预览/分屏兜底（Vditor 内置）。
  - Vditor 默认工具栏含上传/录音等项，本场景暂不接线（点击不生效，无害）；如需精简或接入上传，另行处理。
- 验证口径：`npx tsc --noEmit` 全绿；浏览器实测工具栏存在、表格渲染成网格、编辑区定高且出滚动条、
  大文档输入无明显卡顿。按 AGENTS 规则，前端改动**不跑 `npm run build`**（会打坏在跑的 dev）。
