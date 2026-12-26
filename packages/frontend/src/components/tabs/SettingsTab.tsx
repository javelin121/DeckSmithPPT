'use client';

/**
 * 个人设置（用户系统 v0.8）：两块——
 * - **默认配置**：本人偏好读写，接 /api/settings/preferences（仅作新建任务初始值，不改权限）。
 * - **个人信息**：看自己的积分余额与消耗明细（/api/credits/me，只读）+ 改自己的昵称、手机号
 *   （PATCH /api/auth/me/profile）。用户名、权限、密码不在此页改。
 */
import { useEffect, useState } from 'react';
import {
  Alert, Button, Card, Divider, Empty, Form, Input, InputNumber, message, Select, Space, Statistic, Switch, Table,
} from 'antd';
import { Save, SlidersHorizontal, UserRound } from 'lucide-react';

import {
  getMyCredits, getMyPreferences, getMe, listEngines, saveMyPreferences, updateMyProfile,
  type CreditTransaction,
} from '@/lib/api';
import { timeOrDash } from '@/lib/time';
import { jobCell, taskTypeLabel } from '@/lib/creditsTxn';
import { ellipsisCell } from '@/lib/tableCells';

const REASON_LABEL: Record<string, string> = {
  consume: '任务消耗', consume_media: '配图消耗', recharge: '管理员充值', deduct: '管理员扣除',
  grant_default: '默认发放', merge: '访客并入', usage_unrecorded: '用量未记录',
};

function fmtCredits(n: number | null | undefined): string {
  if (n === null || n === undefined) return '—';
  return String(Number(n.toFixed(4)));
}

export default function SettingsTab() {
  const [form] = Form.useForm();
  const [profileForm] = Form.useForm();
  const [msg, holder] = message.useMessage();
  const [engines, setEngines] = useState<{ value: string; label: string }[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [savingProfile, setSavingProfile] = useState(false);
  const [balance, setBalance] = useState<number>(0);
  const [txns, setTxns] = useState<CreditTransaction[]>([]);
  // 子标签：个人信息 / 默认配置（与系统设置同一交互，不上下堆两张卡）
  const [pane, setPane] = useState<'profile' | 'config'>('profile');

  const panes = [
    { key: 'profile', label: '个人信息', icon: UserRound },
    { key: 'config', label: '默认配置', icon: SlidersHorizontal },
  ] as const;

  useEffect(() => {
    (async () => {
      try {
        const [prefs, engs, me, credits] = await Promise.all([
          getMyPreferences(), listEngines('output'), getMe(), getMyCredits(),
        ]);
        setEngines(engs.map((e) => ({ value: e.name, label: e.display_name || e.name })));
        form.setFieldsValue({
          default_engine: prefs.default_engine ?? undefined,
          default_pages: prefs.default_pages ?? undefined,
          auto_save: prefs.auto_save ?? true,
        });
        profileForm.setFieldsValue({ nickname: me.user?.nickname ?? '', phone: me.user?.phone ?? '' });
        setBalance(credits.balance_credits);
        setTxns(credits.transactions);
      } catch (e) {
        msg.error(e instanceof Error ? e.message : '个人设置加载失败，请刷新页面重试');
      } finally {
        setLoading(false);
      }
    })();
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const handleSave = async () => {
    try {
      const v = await form.validateFields();
      setSaving(true);
      await saveMyPreferences({
        default_engine: v.default_engine ?? null,
        default_pages: v.default_pages ?? null,
        auto_save: v.auto_save,
      });
      msg.success('设置已保存');
    } catch (e) {
      if (e && typeof e === 'object' && 'errorFields' in e) return;
      msg.error(e instanceof Error ? e.message : '保存失败');
    } finally {
      setSaving(false);
    }
  };

  const handleSaveProfile = async () => {
    try {
      const v = await profileForm.validateFields();
      setSavingProfile(true);
      await updateMyProfile({ nickname: v.nickname ?? null, phone: v.phone ?? null });
      msg.success('个人信息已更新');
    } catch (e) {
      if (e && typeof e === 'object' && 'errorFields' in e) return;
      msg.error(e instanceof Error ? e.message : '保存失败');
    } finally {
      setSavingProfile(false);
    }
  };

  const txnColumns = [
    { title: '时间', dataIndex: 'created_at', key: 'created_at', width: 110, render: (v: string) => timeOrDash(v) },
    { title: '事由', dataIndex: 'reason', key: 'reason', width: 120, render: (r: string) => REASON_LABEL[r] || r },
    { title: '类型', key: 'task_type', width: 180, render: (_: unknown, t: CreditTransaction) => ellipsisCell(taskTypeLabel(t)) },
    // 「任务」列：之前账本有 job_id 但没显示，用户只看到"扣了 4.76"却不知是哪一次（ADR-036 消耗来源可核对）
    {
      title: '任务', key: 'job', width: 220, ellipsis: true,
      render: (_: unknown, t: CreditTransaction) => (t.job_id ? jobCell(t) : '—'),
    },
    { title: '变动', dataIndex: 'amount_credits', key: 'amount_credits', width: 100,
      render: (v: number) => <span style={{ color: v < 0 ? '#d4380d' : '#389e0d' }}>{fmtCredits(v)}</span> },
    { title: '变动后', dataIndex: 'balance_after_credits', key: 'balance_after_credits', width: 150,
      render: (v: number | null) => (v === null ? '—' : fmtCredits(v)) },
  ];

  // 个人信息这一路含「我的积分消耗」表（列宽合计 880），沿用 680 限宽会逼出横向滚动；
  // 照系统设置·积分一路的同一处理：放开随浏览器宽度（scroll.x 作最小宽度，窄屏仍可滚）。
  const wrapStyle = pane === 'profile'
    ? { width: '100%' }
    : { maxWidth: 680, margin: '0 auto' };

  return (
    <div style={wrapStyle}>
      {holder}

      <div className="subtabs">
        {panes.map((t) => {
          const Icon = t.icon;
          return (
            <button
              key={t.key}
              className={`subtab${pane === t.key ? ' active' : ''}`}
              onClick={() => setPane(t.key)}
            >
              <Icon size={15} />
              {t.label}
            </button>
          );
        })}
      </div>

      {pane === 'profile' && (
        <Card title="个人信息">
          <Alert
            type="info" showIcon style={{ marginBottom: 16 }}
            message={
              <Space split={<span style={{ color: 'var(--border)' }}>|</span>}>
                <span>当前积分余额</span>
                <Statistic value={balance} precision={2} suffix="积分"
                  valueStyle={{ fontSize: 20, color: balance < 0 ? '#d4380d' : undefined }} />
              </Space>
            }
            description="发起生成、导出、逐页修改等消耗任务会按实际用量扣减积分；余额用尽后需联系管理员充值。"
          />
          <Divider style={{ margin: '8px 0 16px' }}>基本资料</Divider>
          <Form form={profileForm} layout="vertical" disabled={loading}>
            <Form.Item name="nickname" label="昵称" extra="显示给他人看的名称，留空时回落到用户名">
              <Input placeholder="你的昵称" maxLength={40} />
            </Form.Item>
            <Form.Item name="phone" label="手机号">
              <Input placeholder="选填" maxLength={20} />
            </Form.Item>
            <Form.Item>
              <Button type="primary" icon={<Save size={16} />} onClick={handleSaveProfile} loading={savingProfile}>
                保存个人信息
              </Button>
            </Form.Item>
          </Form>

          <Divider style={{ margin: '8px 0 16px' }}>我的积分消耗</Divider>
          {txns.length === 0 && !loading ? <Empty description="暂无积分记录" /> : (
            <Table rowKey="id" size="small" columns={txnColumns} dataSource={txns}
              pagination={false} scroll={{ x: 880 }} />
          )}
        </Card>
      )}

      {pane === 'config' && (
        <Card title="默认配置">
          <Alert
            type="info" showIcon style={{ marginBottom: 16 }}
            message="以下为个人默认值，仅作为新建任务时的初始值，不改变权限（生成设置能否调整由账号权限决定）。"
          />
          <Form form={form} layout="vertical" disabled={loading}>
            <Form.Item name="default_engine" label="默认生成方式">
              <Select allowClear options={engines} placeholder="未设置时使用默认生成方式" />
            </Form.Item>
            <Form.Item name="default_pages" label="默认页数">
              <InputNumber min={1} precision={0} style={{ width: '100%' }} placeholder="未设置时由系统决定页数" />
            </Form.Item>
            <Divider />
            <Form.Item name="auto_save" label="自动保存草稿" valuePropName="checked">
              <Switch />
            </Form.Item>
            <Form.Item>
              <Button type="primary" icon={<Save size={16} />} onClick={handleSave} loading={saving}>
                保存设置
              </Button>
            </Form.Item>
          </Form>
        </Card>
      )}
    </div>
  );
}
