/**
 * 草稿 Markdown 编辑器 —— Vditor 所见即所得（wysiwyg，见 ADR-037）。
 *
 * 选型经过：先试 @uiw/react-md-editor（全文叠层，140KB 每键重排 → 卡且无滚动条），
 * 再试 CodeMirror 6（增量渲染很顺，但只有语法着色：标记可见、表格/引用不渲染、无工具栏，
 * 达不到「所编即所见」）。Vditor 的 wysiwyg 模式直接渲染表格/引用/代码块为 HTML，
 * 自带完整工具栏与「编辑/预览/分屏」模式切换，最贴近目标。
 *
 * 集成纪律（防回归）：
 *  - 非受控：Vditor 自己持有内容；`input` 回调里调用方只写 ref、不 setState → 打字不触发 React 重渲。
 *  - 外部程序化替换（切版本 / AI 改写 / 回退）经 resetToken 递增触发 `setValue`。
 *  - 组件 memo + 调用方传稳定 onChange，挡住上层轮询的无谓重渲。
 *  - 高度依赖 `.draft-edit-tabs` 定高 CSS + Vditor `height:'100%'`，使编辑区撑满抽屉并内部滚动。
 *  - 超大文档可在工具栏「编辑模式」切到 预览/分屏 兜底（Vditor 内置）。
 */
'use client';

import { memo, useEffect, useRef } from 'react';
import 'vditor/dist/index.css';

interface Props {
  /** 外部基准内容（程序化赋值时由父组件更新，经 resetToken 触发载入）。 */
  value: string;
  /** 内容变化回调最新 Markdown；父组件应写入 ref（不 setState），保存时读取。 */
  onChange: (value: string) => void;
  height?: number | string;
  /** 外部重置令牌：递增即以当前 value 整体替换编辑器内容。 */
  resetToken?: number;
}

function MdEditor({ value, onChange, height = 520, resetToken = 0 }: Props) {
  const hostRef = useRef<HTMLDivElement | null>(null);
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const vditorRef = useRef<any>(null);
  // 始终指向最新回调/基准值，避免把它们放进创建依赖导致编辑器重建
  const onChangeRef = useRef(onChange);
  onChangeRef.current = onChange;
  const valueRef = useRef(value);
  valueRef.current = value;

  // 挂载时建一次 Vditor（Vditor 依赖 window，动态 import 以避 SSR）
  useEffect(() => {
    let disposed = false;
    (async () => {
      const mod = await import('vditor');
      const Vditor = mod.default;
      if (disposed || !hostRef.current) return;
      const v = new Vditor(hostRef.current, {
        mode: 'wysiwyg',
        height: height ?? '100%',
        value: valueRef.current,
        lang: 'zh_CN',
        theme: 'classic',
        // 关掉本地缓存：内容一律以父级（后端草稿）为准，避免 Vditor 的 localStorage 草稿串台
        cache: { enable: false },
        input: (val: string) => onChangeRef.current(val),
        // 初始化完成后再校正一次内容（覆盖“创建后才加载好版本内容”的时序）
        after: () => {
          if (vditorRef.current && vditorRef.current.getValue() !== valueRef.current) {
            vditorRef.current.setValue(valueRef.current);
          }
        },
      });
      vditorRef.current = v;
    })();
    return () => {
      disposed = true;
      try {
        vditorRef.current?.destroy?.();
      } catch {
        /* 销毁失败不影响卸载 */
      }
      vditorRef.current = null;
    };
    // 依赖为空：仅挂载/卸载各一次
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // 外部程序化替换（切版本 / AI 改写 / 回退）：resetToken 递增时整体 setValue
  useEffect(() => {
    const v = vditorRef.current;
    if (!v) return;
    if (v.getValue() === value) return;
    v.setValue(value);
    // 依赖刻意只放 resetToken：打字回灌的 value 不应触发整体替换
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [resetToken]);

  return <div ref={hostRef} style={{ height }} />;
}

// memo：上层工作台每隔 2~15 秒轮询会重渲面板树；props 不变时编辑器不再重渲
// （前提：调用方传稳定的 onChange / value / resetToken）。
export default memo(MdEditor);
