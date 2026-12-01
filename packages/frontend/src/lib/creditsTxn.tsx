import type { CreditTransaction } from '@/lib/api';

const TASK_LABEL: Record<string, string> = { draft: '生成草稿', output: '导出演示', revise: '逐页修改' };

/** 「类型」列：任务类型 + 引擎（账本新列；加列之前的旧行与联表值都为空时只显示类型） */
export function taskTypeLabel(t: CreditTransaction): string {
  const type = t.task_type ? (TASK_LABEL[t.task_type] || t.task_type) : '—';
  return t.engine ? `${type} · ${t.engine}` : type;
}

/**
 * 「任务」列：`短号 · 标题`。标题取不到（任务被级联删除、或失败任务未回填标题）只显示短号，
 * 短号是报障核对用的，不能因为没标题就整格空掉。
 */
export function jobCell(t: CreditTransaction): string {
  const short = (t.job_id || '').slice(0, 8);
  return t.job_title ? `${short} · ${t.job_title}` : short;
}
