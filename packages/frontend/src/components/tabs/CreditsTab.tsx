'use client';

/**
 * 积分（ADR-036，仅管理员）。集中管理：默认发放额度 + 模型来源池 + 用户/访客账户 + 消耗记录。
 *
 * 口径：1 积分 = 100 万 token，按任务实际用量据实扣、允许扣成负；余额 ≤ 0 即不可再发起。
 * 单位是「积分」，界面可带小数（内部按微积分整数存，这里只做展示换算）。
 */
import { useCallback, useEffect, useRef, useState } from 'react';
import {
  Button, Empty, Form, InputNumber, message, Modal, Radio, Select, Space, Table, Tag, Tooltip,
} from 'antd';
import { Coins, RefreshCw, Save } from 'lucide-react';

import {
  chargeCreditIdentity, chargeCreditProvider, getCreditOverview,
  listCreditTransactions, setCreditDefaults,
  type CreditAccount, type CreditOverview, type CreditProvider, type CreditTransaction,
} from '@/lib/api';
import { timeOrDash } from '@/lib/time';
import { jobCell, taskTypeLabel } from '@/lib/creditsTxn';
import { ellipsisCell } from '@/lib/tableCells';

const KIND_LABEL: Record<string, string> = { user: '用户', visitor: '访客' };
const REASON_LABEL: Record<string, string> = {
  consume: '任务消耗', consume_media: '配图消耗', recharge: '管理员充值', deduct: '管理员扣除',
  grant_default: '默认发放', merge: '访客并入', usage_unrecorded: '用量未记录',
};

// 左侧标题导航（三级菜单：系统设置 › 积分 › 这四块）——滚动定位式：点标题平滑滚到该块，滚动时自动高亮
const SECTIONS = [
  { id: 'defaults', label: '默认发放额度' },
  { id: 'providers', label: '模型来源积分' },
  { id: 'accounts', label: '用户与访客积分' },
  { id: 'txns', label: '积分消耗记录' },
] as const;
type SectionId = typeof SECTIONS[number]['id'];

/** 积分展示：最多 4 位小数、去尾零；负数原样（界面不抹平透支这个事实）。 */
function fmtCredits(n: number | null | undefined): string {
  if (n === null || n === undefined) return '—';
  return String(Number(n.toFixed(4)));
}
const balanceCell = (v: number) => (
  <span style={{ color: v < 0 ? '#d4380d' : undefined, fontWeight: 600 }}>{fmtCredits(v)}</span>
);

type ChargeTarget =
  | { kind: 'identity'; id: string; name: string }
  | { kind: 'provider'; id: string; name: string };

export default function CreditsTab() {
  const [msg, holder] = message.useMessage();
  const [overview, setOverview] = useState<CreditOverview | null>(null);
  const [txns, setTxns] = useState<CreditTransaction[]>([]);
  const [loading, setLoading] = useState(true);
  const [subjectFilter, setSubjectFilter] = useState<string | undefined>();
  const [reasonFilter, setReasonFilter] = useState<string | undefined>();

  // 默认额度编辑
  const [defaultsForm] = Form.useForm();
  const [savingDefaults, setSavingDefaults] = useState(false);

  // 充值/扣除弹窗
  const [charge, setCharge] = useState<ChargeTarget | null>(null);
  const [chargeMode, setChargeMode] = useState<'recharge' | 'deduct'>('recharge');
  const [chargeAmount, setChargeAmount] = useState<number | null>(null);
  const [charging, setCharging] = useState(false);

  // 滚动定位：右侧内容在自己的滚动容器里，左侧导航点击滚动到对应块、滚动反查高亮
  const paneRef = useRef<HTMLDivElement>(null);
  const secRefs = useRef<Partial<Record<SectionId, HTMLDivElement | null>>>({});
  const [active, setActive] = useState<SectionId>('defaults');

  const jump = (id: SectionId) => {
    const pane = paneRef.current;
    const el = secRefs.current[id];
    if (pane && el) {
      pane.scrollTo({ top: el.offsetTop - 8, behavior: 'smooth' });
      setActive(id);
    }
  };

  const handleScroll = () => {
    const pane = paneRef.current;
    if (!pane) return;
    let cur: SectionId = SECTIONS[0].id;
    for (const s of SECTIONS) {
      const el = secRefs.current[s.id];
      if (el && el.offsetTop - 120 <= pane.scrollTop) cur = s.id;
    }
    setActive(cur);
  };

  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      const [ov, tx] = await Promise.all([
        getCreditOverview(),
        listCreditTransactions({ subject_id: subjectFilter, reason: reasonFilter, limit: 200 }),
      ]);
      setOverview(ov);
      setTxns(tx);
      defaultsForm.setFieldsValue({
        new_user_credits: ov.defaults.new_user_credits,
        new_visitor_credits: ov.defaults.new_visitor_credits,
      });
    } catch (e) {
      msg.error(e instanceof Error ? e.message : '积分数据加载失败，请刷新页面重试');
    } finally {
      setLoading(false);
    }
  }, [subjectFilter, reasonFilter]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => { refresh(); }, [refresh]);

  const saveDefaults = async () => {
    try {
      const v = await defaultsForm.validateFields();
      setSavingDefaults(true);
      await setCreditDefaults(v.new_user_credits, v.new_visitor_credits);
      msg.success('默认发放额度已保存，只影响之后新建的账户');
      refresh();
    } catch (e) {
      if (e && typeof e === 'object' && 'errorFields' in e) return;
      msg.error(e instanceof Error ? e.message : '保存失败');
    } finally {
      setSavingDefaults(false);
    }
  };

  const openCharge = (target: ChargeTarget, mode: 'recharge' | 'deduct') => {
    setCharge(target); setChargeMode(mode); setChargeAmount(null);
  };

  const submitCharge = async () => {
    if (!charge || !chargeAmount || chargeAmount <= 0) { msg.error('请输入大于 0 的积分数'); return; }
    const delta = chargeMode === 'recharge' ? chargeAmount : -chargeAmount;
    setCharging(true);
    try {
      if (charge.kind === 'identity') await chargeCreditIdentity(charge.id, delta);
      else await chargeCreditProvider(charge.id, delta);
      msg.success(chargeMode === 'recharge' ? '已充值' : '已扣除');
      setCharge(null);
      refresh();
    } catch (e) {
      msg.error(e instanceof Error ? e.message : '操作失败');
    } finally {
      setCharging(false);
    }
  };

  const providerColumns = [
    { title: '模型来源', dataIndex: 'name', key: 'name', width: 240, render: (v: string) => ellipsisCell(v) },
    {
      title: '生效中', dataIndex: 'is_active', key: 'is_active', width: 90,
      render: (v: boolean) => (v ? <Tag color="blue">生效</Tag> : '—'),
    },
    {
      title: '积分余额', dataIndex: 'credit_balance', key: 'credit_balance', width: 140,
      render: (v: number | null) => (v === null ? <Tooltip title="未配置该来源额度，不受来源限制"><span>未设置</span></Tooltip> : balanceCell(v)),
    },
    {
      title: '操作', key: 'actions', width: 180, fixed: 'right' as const,
      render: (_: unknown, p: CreditProvider) => (
        <Space size="small">
          <Button size="small" onClick={() => openCharge({ kind: 'provider', id: p.provider_id, name: p.name }, 'recharge')}>充值</Button>
          <Button size="small" danger onClick={() => openCharge({ kind: 'provider', id: p.provider_id, name: p.name }, 'deduct')}>扣除</Button>
        </Space>
      ),
    },
  ];

  const accountColumns = [
    { title: '名称', dataIndex: 'display_name', key: 'display_name', width: 200, render: (v: string | null) => (v ? ellipsisCell(v) : '—') },
    {
      title: '身份', dataIndex: 'subject_kind', key: 'subject_kind', width: 80,
      render: (k: string) => <Tag color={k === 'visitor' ? 'orange' : 'default'}>{KIND_LABEL[k] || k}</Tag>,
    },
    { title: '积分余额', dataIndex: 'balance_credits', key: 'balance_credits', width: 170,
      render: (v: number, a: CreditAccount) => (
        <Space size={6}>{balanceCell(v)}{a.provisioned === false && <Tag>未发放</Tag>}</Space>
      ) },
    { title: '最近更新', dataIndex: 'updated_at', key: 'updated_at', width: 170, render: (v: string | null) => timeOrDash(v) },
    {
      title: '操作', key: 'actions', width: 240, fixed: 'right' as const,
      render: (_: unknown, a: CreditAccount) => (
        <Space size="small">
          <Button size="small" onClick={() => openCharge({ kind: 'identity', id: a.subject_id, name: a.display_name || a.subject_id }, 'recharge')}>充值</Button>
          <Button size="small" danger onClick={() => openCharge({ kind: 'identity', id: a.subject_id, name: a.display_name || a.subject_id }, 'deduct')}>扣除</Button>
          <Button size="small" onClick={() => setSubjectFilter(a.subject_id)}>看明细</Button>
        </Space>
      ),
    },
  ];

  /** 来源池显示名：overview 里有就显示名字，没有（已删来源）回落 id 前缀 */
  const providerName = (providerId: string | null | undefined): string =>
    (providerId && overview?.providers.find(p => p.provider_id === providerId)?.name) || providerId?.slice(0, 8) || '—';

  const txnColumns = [
    { title: '时间', dataIndex: 'created_at', key: 'created_at', width: 110, render: (v: string) => timeOrDash(v) },
    {
      title: '对象', key: 'who', width: 180, render: (_: unknown, t: CreditTransaction) =>
        ellipsisCell(
          t.scope === 'provider'
            ? `模型来源 ${providerName(t.provider_id)}`   // 来源名而非 id 前缀：管理员同样要能看懂"扣的哪个池"
            : `${(t.subject_id && overview?.accounts.find(a => a.subject_id === t.subject_id)?.display_name) || t.subject_id?.slice(0, 8) || '—'}`,
        ),
    },
    { title: '事由', dataIndex: 'reason', key: 'reason', width: 110, render: (r: string) => REASON_LABEL[r] || r },
    { title: '类型', key: 'task_type', width: 180, render: (_: unknown, t: CreditTransaction) => ellipsisCell(taskTypeLabel(t)) },
    {
      title: '任务', key: 'job', width: 220, ellipsis: true,
      render: (_: unknown, t: CreditTransaction) => (t.job_id ? jobCell(t) : '—'),
    },
    { title: '变动', dataIndex: 'amount_credits', key: 'amount_credits', width: 100, render: (v: number) => balanceCell(v) },
    { title: '变动后', dataIndex: 'balance_after_credits', key: 'balance_after_credits', width: 150, render: (v: number | null) => (v === null ? '—' : fmtCredits(v)) },
  ];

  const subjectOptions = (overview?.accounts || []).map(a => ({
    value: a.subject_id, label: a.display_name || `${KIND_LABEL[a.subject_kind]} ${a.subject_id.slice(0, 8)}`,
  }));

  return (
    <div className="credit-block">
      {holder}

      {/* 左侧标题导航：合成在整块内，选中用主题紫，点击块内滚动定位、滚动自动高亮 */}
      <nav className="credit-nav">
        <div className="cap">积分</div>
        {SECTIONS.map((s) => (
          <a key={s.id} className={active === s.id ? 'active' : ''} onClick={() => jump(s.id)}>
            <span className="bar" />
            {s.label}
          </a>
        ))}
      </nav>

      {/* 右侧内容：块内自带滚动，四块连续往下排 */}
      <div ref={paneRef} onScroll={handleScroll} className="credit-body">
        <div className="credit-sec" ref={(el) => { secRefs.current.defaults = el; }}>
          <div className="hd">
            <div>
              <div className="h">默认发放额度</div>
              <div className="d">新建用户、新访客首次使用时按此起手；只影响之后新建的账户。</div>
            </div>
            <Button size="small" icon={<RefreshCw size={13} />} onClick={refresh}>刷新</Button>
          </div>
          <Form form={defaultsForm} layout="inline">
            <Form.Item name="new_user_credits" label="新用户" rules={[{ required: true, message: '请输入' }]}>
              <InputNumber min={0} step={1} addonAfter="积分" style={{ width: 160 }} />
            </Form.Item>
            <Form.Item name="new_visitor_credits" label="新访客" rules={[{ required: true, message: '请输入' }]}>
              <InputNumber min={0} step={1} addonAfter="积分" style={{ width: 160 }} />
            </Form.Item>
            <Form.Item>
              <Button type="primary" icon={<Save size={14} />} loading={savingDefaults} onClick={saveDefaults}>保存</Button>
            </Form.Item>
          </Form>
        </div>

        <div className="credit-sec" ref={(el) => { secRefs.current.providers = el; }}>
          <div className="hd">
            <div>
              <div className="h">模型来源积分</div>
              <div className="d">每个来源的供货天花板；扣空即该来源停用（未设置＝不限量）。</div>
            </div>
          </div>
          <Table rowKey="provider_id" loading={loading} size="middle" columns={providerColumns}
            dataSource={overview?.providers || []} pagination={false} scroll={{ x: 650 }} />
        </div>

        <div className="credit-sec" ref={(el) => { secRefs.current.accounts = el; }}>
          <div className="hd">
            <div>
              <div className="h">用户与访客积分</div>
              <div className="d">列出所有注册用户；标「未发放」的还没建账，点「充值」即为其建账并存入所充数额。</div>
            </div>
          </div>
          <Table rowKey="subject_id" loading={loading} size="middle" columns={accountColumns}
            dataSource={overview?.accounts || []} pagination={false} scroll={{ x: 860 }} />
        </div>

        <div className="credit-sec" ref={(el) => { secRefs.current.txns = el; }}>
          <div className="hd">
            <div>
              <div className="h">积分消耗记录</div>
              <div className="d">谁、何时、因为什么、动了多少、变动后余额。</div>
            </div>
            <Space size="small">
              <Select allowClear placeholder="按对象筛" style={{ width: 180 }} value={subjectFilter}
                onChange={setSubjectFilter} options={subjectOptions} />
              <Select allowClear placeholder="按事由筛" style={{ width: 140 }} value={reasonFilter}
                onChange={setReasonFilter}
                options={Object.entries(REASON_LABEL).map(([value, label]) => ({ value, label }))} />
              {(subjectFilter || reasonFilter) && <Button size="small" onClick={() => { setSubjectFilter(undefined); setReasonFilter(undefined); }}>清除筛选</Button>}
            </Space>
          </div>
          {txns.length === 0 && !loading ? <Empty description="暂无积分记录" /> : (
            <Table rowKey="id" loading={loading} size="middle" columns={txnColumns}
              dataSource={txns} pagination={{ pageSize: 20 }} scroll={{ x: 1050 }} />
          )}
        </div>
      </div>

      <Modal
        open={!!charge}
        title={<span><Coins size={16} style={{ marginRight: 6 }} />{charge?.name} · {chargeMode === 'recharge' ? '充值' : '扣除'}积分</span>}
        onOk={submitCharge}
        onCancel={() => setCharge(null)}
        confirmLoading={charging}
        okText="确认"
        cancelText="取消"
        centered
        destroyOnHidden
      >
        <Space direction="vertical" style={{ width: '100%' }} size={16}>
          <Radio.Group value={chargeMode} onChange={(e) => setChargeMode(e.target.value)}>
            <Radio.Button value="recharge">充值</Radio.Button>
            <Radio.Button value="deduct">扣除</Radio.Button>
          </Radio.Group>
          <InputNumber autoFocus min={0.0001} step={1} style={{ width: '100%' }} addonAfter="积分"
            placeholder="请输入积分数" value={chargeAmount}
            onChange={(v) => setChargeAmount(typeof v === 'number' ? v : (v == null ? null : Number(v)))} />
        </Space>
      </Modal>
    </div>
  );
}
