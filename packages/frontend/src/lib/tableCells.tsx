/**
 * 表格单元格通用件：长文本列「超出省略 + 悬浮看全文」。
 *
 * 用法：给列设一个贴合内容的 `width`，再 `render: (v) => ellipsisCell(v)`。
 * 单元格内层 span 负责截断（nowrap + ellipsis），antd Tooltip 负责悬浮显示完整值——
 * 这样长内容既不折行撑高、也不被无声截断，短内容也不会把整列撑宽。
 */
import type { ReactNode } from 'react';
import { Tooltip } from 'antd';

export function ellipsisCell(text: ReactNode, title?: string): ReactNode {
  const tip = title ?? (typeof text === 'string' ? text : undefined);
  return (
    <Tooltip title={tip} placement="topLeft">
      <span
        style={{
          display: 'block',
          overflow: 'hidden',
          textOverflow: 'ellipsis',
          whiteSpace: 'nowrap',
        }}
      >
        {text}
      </span>
    </Tooltip>
  );
}
