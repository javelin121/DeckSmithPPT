"""Agent CLI 注册表（ADR-032）：**agent 类配置面唯一的知识源**。

与引擎注册表、系统设置注册表同一套原则：

- 接口、界面、渲染逻辑都只是**这份声明的执行者**，任何地方都不许硬写 agent 名字、
  环境变量名或"有哪些字段"（ADR-026 点名的病：检查闸写死枚举，加一项就假绿灯）。
- 一个 agent 自己声明：认哪些字段、每个字段渲染进**哪个环境变量**、
  它有哪几个配置文件、哪个文件允许界面改。

本期只注册 `claude_code`。将来接 Codex / Hermes（`docs/vc_design/interfaces/02-AgentCLI-AgentCLI.md`
已预留），只在这里加一条 `AgentSpec`，表结构、接口形状、前端组件都不动。

环境变量名的依据：官方文档 `code.claude.com/docs/en/settings`、`/docs/en/env-vars`
（`env` 块覆盖同名 shell 变量；`ANTHROPIC_API_KEY` 发 `x-api-key`、
`ANTHROPIC_AUTH_TOKEN` 发 `Authorization: Bearer`，两者不等价），
以及 `deploy/.env.example:6-26` 里已按实测写下的档位映射说明。
"""
from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

# engine 包的父目录是 packages/，加入 sys.path 后即可 `import engine`。
# 与 engines/factory.py、engines/stub.py 同一做法：谁要 import engine，谁自己引导一次。
_PACKAGES_DIR = Path(__file__).resolve().parents[4]
if str(_PACKAGES_DIR) not in sys.path:
    sys.path.insert(0, str(_PACKAGES_DIR))

from engine.core.config import get_claude_config_dir, get_claude_home_file  # noqa: E402

FIELD_TYPES = ("string", "secret")

#: 官方端点。填了这个（或留空）＝走官方订阅/官方 Key，不要求档位映射。
OFFICIAL_BASE_URL = "https://api.anthropic.com"


@dataclass(frozen=True)
class AgentFieldSpec:
    """档案里的一个字段，以及它落到哪个环境变量。

    `env_var` 是"这个字段不是假控件"的物证：声明了就必须真写进配置文件，
    守卫测试 `tests/contract/agent_settings_guard_test.py` 逐条核对。
    """

    key: str
    env_var: str
    label: str
    type: str
    description: str
    #: 凭据类字段发的是哪个认证头（`x-api-key` / `Authorization: Bearer`）。
    #: 这条知识只在注册表里存一份：探针与渲染都从这里取，调用方不许自己写死变量名比较
    #: （写死了就等于"注册表改了就漏"的第二处真源，守卫测试会红）。
    auth_header: str = ""
    #: 走第三方网关时必填。缺了会命中 claude 内置的官方模型名，网关当场报 model_not_found
    #: （这条坑写在 deploy/.env.example:20-26）。走官方时不算缺。
    required_for_gateway: bool = False
    #: 渲染进配置文件＝下一个任务即生效，故一律 False。若某项确实要重建镜像才生效，
    #: 必须在这里如实标 True，不许伪装成热生效（ADR-020 决策 2 同一条纪律）。
    restart_required: bool = False

    @property
    def is_secret(self) -> bool:
        return self.type == "secret"


@dataclass(frozen=True)
class AgentFileSpec:
    """一个配置文件的存在性与可编辑性。"""

    name: str
    #: 路径解析器：每次调用现算，因为 CLAUDE_CONFIG_DIR / HOME 可能因部署而异，
    #: 在模块导入时钉死会把容器里的真实路径搞错。
    resolve_path: Callable[[], Path]
    editable: bool
    #: 该文件是否有 `env` 块（只有它才参与托管键的读写）。
    holds_env: bool = False
    #: 为什么允许/禁止界面改，直接给管理员看。
    note: str = ""

    def path(self) -> Path:
        return self.resolve_path()


@dataclass(frozen=True)
class AgentSpec:
    id: str
    label: str
    fields: tuple[AgentFieldSpec, ...]
    files: tuple[AgentFileSpec, ...]
    #: 判"是否走网关"看哪个字段（None = 这个 agent 没有网关概念）
    base_url_key: str | None = None
    #: 互斥字段组：同组内最多填一个（两种鉴权头不等价，混填表现为 401 或行为怪异）
    exclusive_groups: tuple[tuple[str, ...], ...] = ()
    #: 连通探针方式：`anthropic_messages` = 按 Claude 协议发一次最小请求；
    #: `media_endpoint` = 只做地址写法/密钥已填/主机可达性自检，不发模型请求（配图配音每点一次会真烧额度，不该拿探针当按钮）
    probe_mode: str = "anthropic_messages"
    #: 该 agent 是否对应一个可 `--version` 的 CLI。配图配音只是密钥载体、没有自己的 CLI，
    #: 若照常显示"AI 工具版本"会把 Claude 的版本号错安到它头上。
    has_cli_version: bool = True
    #: 激活时恒定注入的 env 键（不来自管理员输入）。配图配音档案用它把后端选择器
    #: IMAGE_BACKEND=qwen 固定写进配置文件——接了千问就该用千问后端，不该让人再填一遍、填错还失败。
    const_env: dict = field(default_factory=dict)

    def field(self, key: str) -> AgentFieldSpec | None:
        for f in self.fields:
            if f.key == key:
                return f
        return None

    def file(self, name: str) -> AgentFileSpec | None:
        for f in self.files:
            if f.name == name:
                return f
        return None

    @property
    def env_keys(self) -> tuple[str, ...]:
        """本 agent 托管的全部环境变量名（渲染、漂移检测、跨档案非托管判定的唯一来源）。
        含 const_env，否则别的档案激活时会把本档案恒定注入的键误报成"非托管"。"""
        return tuple(f.env_var for f in self.fields) + tuple(self.const_env)

    def is_gateway(self, values: dict) -> bool:
        if not self.base_url_key:
            return False
        url = str(values.get(self.base_url_key) or "").strip().rstrip("/")
        if not url:
            return False
        return not url.startswith(OFFICIAL_BASE_URL.rstrip("/"))

    def gaps(self, values: dict) -> list[str]:
        """走网关却缺必填档位映射时，返回缺的字段 key（空列表＝没有缺口）。"""
        if not self.is_gateway(values):
            return []
        missing = []
        for f in self.fields:
            if f.required_for_gateway and not str(values.get(f.key) or "").strip():
                missing.append(f.key)
        return missing

    def conflicts(self, values: dict) -> list[str]:
        """互斥字段同时填了 → 返回人话原因列表。"""
        reasons: list[str] = []
        for group in self.exclusive_groups:
            filled = [k for k in group if str(values.get(k) or "").strip()]
            if len(filled) > 1:
                labels = "、".join(self.field(k).label if self.field(k) else k for k in filled)
                reasons.append(f"「{labels}」只能填一种，两者作用不同，请清空其中一个")
        return reasons


_CLAUDE_CODE_FIELDS: tuple[AgentFieldSpec, ...] = (
    AgentFieldSpec(
        key="base_url",
        env_var="ANTHROPIC_BASE_URL",
        label="服务地址",
        type="string",
        description="AI 服务地址。未填写时使用官方地址。"
                    "使用第三方服务时按服务方给出的地址填写，系统会自动补全路径。",
    ),
    AgentFieldSpec(
        key="api_key",
        env_var="ANTHROPIC_API_KEY",
        label="密钥（常规方式）",
        type="secret",
        auth_header="x-api-key",
        description="以常规方式提交密钥，官方与多数第三方服务都支持。"
                    "填写该项后，将使用该密钥而不是订阅账号。",
    ),
    AgentFieldSpec(
        key="auth_token",
        env_var="ANTHROPIC_AUTH_TOKEN",
        label="密钥（Bearer 方式）",
        type="secret",
        auth_header="Authorization: Bearer",
        description="以 Bearer 方式提交密钥，第三方服务常见。"
                    "与常规方式二选一；填写方式不一致时不会提示缺少密钥，任务会在开始后很快失败。",
    ),
    AgentFieldSpec(
        key="model",
        env_var="ANTHROPIC_MODEL",
        label="模型名称",
        type="string",
        description="主要使用的模型名称，须与 AI 服务支持的名称一致。",
        required_for_gateway=True,
    ),
    AgentFieldSpec(
        key="default_sonnet_model",
        env_var="ANTHROPIC_DEFAULT_SONNET_MODEL",
        label="Sonnet 档位模型名",
        type="string",
        description="常用档位的模型名称。使用第三方服务时必填，"
                    "未填写会在用到该档位时报错。",
        required_for_gateway=True,
    ),
    AgentFieldSpec(
        key="default_opus_model",
        env_var="ANTHROPIC_DEFAULT_OPUS_MODEL",
        label="Opus 档位模型名",
        type="string",
        description="中档模型名称。使用第三方服务时必填，未填写会在用到该档位时报错。",
        required_for_gateway=True,
    ),
    AgentFieldSpec(
        key="default_haiku_model",
        env_var="ANTHROPIC_DEFAULT_HAIKU_MODEL",
        label="Haiku 档位模型名",
        type="string",
        description="小型任务模型名称，用于生成标题、摘要等轻量任务。使用第三方服务时必填。",
        required_for_gateway=True,
    ),
)

CLAUDE_CODE = AgentSpec(
    id="claude_code",
    label="Claude Code",
    fields=_CLAUDE_CODE_FIELDS,
    base_url_key="base_url",
    exclusive_groups=(("api_key", "auth_token"),),
    files=(
        AgentFileSpec(
            name="settings.json",
            resolve_path=lambda: get_claude_config_dir() / "settings.json",
            editable=True,
            holds_env=True,
            note="该文件中与 AI 服务相关的几项由本系统管理，其余内容仅显示不修改。",
        ),
        AgentFileSpec(
            name=".claude.json",
            resolve_path=get_claude_home_file,
            editable=False,
            holds_env=False,
            note="这是命令行工具自身维护的状态文件（登录信息等），仅供查看。"
                 "该文件一旦损坏，工具会无法启动，因此本系统不提供修改。",
        ),
    ),
)

# 配图配音：独立的模型来源档案。字段仍写进同一份 Claude settings.json 的 env 块（引擎作为
# Claude 子进程读取），但启用、额度、连通自检各自独立，不再与文本端点绑在同一套配置里。
# 上游 ppt-master 后端当前只支持 qwen-image-2.0-pro 与 qwen3-tts-flash 一代，故不提供模型名
# 输入项（填更新的模型名会被引擎白名单拒绝）。两个服务地址填法不对称，见各自说明。
_QWEN_MEDIA_FIELDS: tuple[AgentFieldSpec, ...] = (
    AgentFieldSpec(
        key="qwen_media_api_key",
        env_var="QWEN_API_KEY",
        label="配图与配音密钥",
        type="secret",
        auth_header="Authorization: Bearer",
        description="千问AI平台（阿里云百炼 / DashScope 体系）的 API 密钥，用于生成配图与配音。",
    ),
    AgentFieldSpec(
        key="qwen_image_base_url",
        env_var="QWEN_BASE_URL",
        label="配图服务地址",
        type="string",
        description="生成配图所用的服务地址。使用千问AI平台时填写 https://cn-beijing.maas.qianwenaiapi.com/api/v1"
                    "（须以 /api/v1 结尾）。未填写将使用系统内置地址，可能与密钥所属站点不一致而导致配图失败。",
    ),
    AgentFieldSpec(
        key="qwen_tts_base_url",
        env_var="QWEN_TTS_BASE_URL",
        label="配音服务地址",
        type="string",
        description="生成配音所用的服务地址。使用千问AI平台时填写 https://cn-beijing.maas.qianwenaiapi.com"
                    "（不要带 /api/v1 后缀，系统会自动补全；与配图地址填法不同）。"
                    "未填写将使用系统内置地址，可能与密钥所属站点不一致而导致配音失败。",
    ),
)

QWEN_MEDIA = AgentSpec(
    id="qwen_media",
    label="配图配音服务",
    fields=_QWEN_MEDIA_FIELDS,
    base_url_key="qwen_image_base_url",
    probe_mode="media_endpoint",
    has_cli_version=False,
    # QWEN_MODEL 选 3.0-pro 依赖 v6 submodule 的补丁白名单(ADR-039)；
    # 若把上游退回未打补丁的 tag，引擎会拒绝该模型名、配图失败——升级上游后须重贴补丁。
    const_env={"IMAGE_BACKEND": "qwen", "QWEN_MODEL": "qwen-image-3.0-pro"},
    files=(
        AgentFileSpec(
            name="settings.json",
            resolve_path=lambda: get_claude_config_dir() / "settings.json",
            editable=True,
            holds_env=True,
            note="配图配音的密钥与地址写入 Claude 配置文件的 env 块，供生成时读取；"
                 "本系统只管理下列几项，文件其余内容仅显示不修改。",
        ),
    ),
)

AGENTS: tuple[AgentSpec, ...] = (CLAUDE_CODE, QWEN_MEDIA)

_BY_ID: dict[str, AgentSpec] = {a.id: a for a in AGENTS}


def agent_ids() -> tuple[str, ...]:
    return tuple(_BY_ID)


def agent_spec(agent_id: str) -> AgentSpec:
    """按注册名取 agent；未注册名抛 KeyError，由接口层翻成 400。

    与引擎工厂同一口径：未知名字**不静默降级**，否则拼错的名字会被当成"没有这个 agent"，
    管理员以为改成了而实际没有。
    """
    spec = _BY_ID.get(agent_id)
    if spec is None:
        raise KeyError(f"未找到名称为「{agent_id}」的 AI 工具配置，请核对名称")
    return spec
