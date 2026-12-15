"""SQLAlchemy 数据模型：项目表、任务表、草稿表、草稿版本表、演示文件表、子演示文件表。

一行 = 一个实体。列 = 实体的属性。
SQLite 不支持原生 JSON 列，用 Text 存 JSON 字符串；时间存 ISO 字符串便于序列化。
"""
from sqlalchemy import (
    Integer, String, Text, ForeignKey, Index, text, create_engine,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker, relationship


class Base(DeclarativeBase):
    """所有表的基类（SQLAlchemy 要求的统一地基）。"""


class Project(Base):
    """项目表：顶层聚合根，管理所有相关任务。"""
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    project_name: Mapped[str] = mapped_column(String(255))  # 与 contracts 对齐
    current_draft_id: Mapped[str | None] = mapped_column(String(64), nullable=True)  # 与 contracts 对齐
    current_draft_version: Mapped[str | None] = mapped_column(String(32), nullable=True)  # 与 contracts 对齐
    created_at: Mapped[str] = mapped_column(String(32))
    updated_at: Mapped[str] = mapped_column(String(32))
    # 归属主体（用户系统 v0.8）：owner_user_id 指向真实用户；未登录试用先挂 visitor_id、
    # owner_user_id 留 NULL（= 未认领），登录或管理员代为认领后写入 owner_user_id。
    # 迁移走 _MIGRATIONS 补列（可空，不升 SCHEMA_VERSION）。
    owner_user_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("users.user_id"), nullable=True, index=True)
    visitor_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)

    # 关系
    jobs: Mapped[list["Job"]] = relationship("Job", back_populates="project", lazy="dynamic")
    drafts: Mapped[list["Draft"]] = relationship("Draft", back_populates="project", lazy="dynamic")
    presentations: Mapped[list["Presentation"]] = relationship("Presentation", back_populates="project", lazy="dynamic")


class Job(Base):
    """任务表：记录一次 PPT 生成请求的全生命周期。
    
    任务类型：
    - 草稿引擎任务（task_type=draft）：调用草稿生成引擎，将用户文件转化为 Markdown 草稿
    - 输出引擎任务（task_type=output）：调用输出引擎，将草稿内容生成最终展示文件
    - 修改任务（task_type=revise）：对已有版本逐页改后重导出，产出子演示文件（ADR-023）；
      走独立快通道、不进生成排队闸（ADR-024）
    
    状态（与 contracts 的 JobStatus 一致，见 ADR-018 分层枚举）：
    - queued：已入库、等待调度认领，引擎子进程尚未 fork 成功
    - running：引擎子进程已在执行
    - completed / failed / timeout / cancelled：四个终态，不可逆
    判"是否还在推进"用 {queued, running}，不要用"是否等于 running"（ADR-018 消费侧口径）。
    """
    __tablename__ = "jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    project_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("projects.project_id"), nullable=True, index=True)
    task_type: Mapped[str] = mapped_column(String(16), default="draft")  # draft=草稿引擎任务，output=输出引擎任务
    status: Mapped[str] = mapped_column(String(16), default="queued", index=True)
    status_detail: Mapped[str | None] = mapped_column(Text, nullable=True)  # 状态明细（引擎当前正在做什么）
    # ── 调度器内部字段（ADR-019 决策 3；**不进契约**，编排层私有状态）──
    # 两段式认领：先把 queued 行的槽位占住（写 claimed_by），fork 成功后才 CAS 成 running。
    # 不这么做的后果：契约把 queued 定义为"子进程尚未 fork 成功"，先置 running 再 fork 会让
    # fork 失败的行冒充 running。
    claimed_by: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)  # "host:pid"
    claimed_at: Mapped[str | None] = mapped_column(String(32), nullable=True)               # 占位时刻（判陈旧用）
    started_at: Mapped[str | None] = mapped_column(String(32), nullable=True)               # 真正开始跑引擎的时刻，超时预算的起点
    engine_job_id: Mapped[str | None] = mapped_column(String(128), nullable=True)  # 与 contracts 对齐：引擎任务编号
    title: Mapped[str | None] = mapped_column(String(255), nullable=True)  # 可选，可从源材料提取或由 AI 自动生成
    pages: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 可选，可由 AI 决定或使用默认值
    engine: Mapped[str] = mapped_column(String(64))
    agent: Mapped[str] = mapped_column(String(32), default="claude")
    # 内容风格：可空。NULL = 用户没选（不是"选了默认值"），引擎据此决定要不要下发这一项。
    # 历史行仍带建表时填的 marketing_promo，不回填、不改动。
    content_style: Mapped[str | None] = mapped_column(String(64), nullable=True, default=None)

    # 引擎特定参数（style/mode/...），存为 JSON 文本
    engine_params: Mapped[str] = mapped_column(Text, default="{}")

    content: Mapped[str | None] = mapped_column(Text, nullable=True)
    # 本任务实际所用模型来源（供应商档案）的快照。ADR-036：在调度器 fork 认领时写入当时生效的
    # AgentProvider.provider_id，终态据此扣对应来源的积分池——不这么做的后果：管理员中途切换生效
    # 档案，会把账扣到"换了之后的那套"上，扣错缸。可空：未配来源 / 存量任务为 NULL。
    # 迁移走 _MIGRATIONS 补列（可空，不升 SCHEMA_VERSION）。
    provider_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    # 本任务所用技能的版本快照（提交时按引擎 skill_version 钩子读上游说明书）。
    # 为什么要入库而不是查当前注册表：技能会随出包升级，事后看旧任务时"现在这版"
    # 已不等于"当时那版"——2026-12-09 就是靠当前值反推旧成品吃了亏。
    # 可空：读不到版本的引擎（或存量任务）为 NULL，界面不显示。迁移走 _MIGRATIONS，不升 SCHEMA_VERSION。
    skill_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 素材来源（JSON 文本）。ADR-019 决策 2 把 engine.submit 从请求线程搬进调度器，
    # 于是认领时必须能还原 sources —— 它原先只在请求线程的栈上活着，从不入库。
    # 这是搬家的**硬前置**：漏了这一列，带上传文件的草稿任务会静默丢掉素材。
    sources: Mapped[str | None] = mapped_column(Text, nullable=True)
    # 修改任务（task_type=revise）的输入：JSON 文本，存 {source_task_id, root_presentation_id,
    # parent_sub_presentation_id, pages, instruction}。调度器认领 revise 任务时要靠它调
    # engine.revise（同 sources 之于 submit 的理由，ADR-019 决策 2 / ADR-023）。非 revise 任务为 NULL。
    revise_meta: Mapped[str | None] = mapped_column(Text, nullable=True)
    draft_content: Mapped[str | None] = mapped_column(Text, nullable=True)
    draft_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    draft_id: Mapped[str | None] = mapped_column(String(64), nullable=True)  # 输出任务所用的草稿
    draft_version: Mapped[str | None] = mapped_column(String(32), nullable=True)  # 所用草稿版本号（演示文件命名用）
    result_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    # 本任务引擎主会话累计的 token 消耗，存为 JSON 文本（与 engine_params 同一存法）。
    # NULL = 未记录（存量任务、或引擎不上报用量），不得用 "0" 冒充（ADR-016）
    token_usage: Mapped[str | None] = mapped_column(Text, nullable=True)
    # 账本实扣（ADR-036 消耗来源可核对）：终态扣费成功后由调用方回写，微积分整数。
    # NULL = 未入账（用量未记录、或扣账异常），不得用 0 冒充。
    credits_charged: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 非 token 资产计量（ADR-040）：JSON 文本（与 token_usage 同一存法），形如
    # {"images": {"1K": n, "2K": m}, "audio_seconds": 0}。NULL＝引擎未实现钩子或无此类产物，
    # 计费按 0 处理；与 token_usage 正交，张数不得进 token 数。
    asset_usage: Mapped[str | None] = mapped_column(Text, nullable=True)
    # 图音来源快照（ADR-040）：调度器 fork 时写入 qwen_media 的 active 档案 id，与文本
    # provider_id 同纪律（不缓存、fork 后不改）。NULL＝无生效档案/快照失败——终态
    # "不扣来源池、身份池照记"，与文本侧完全同口径。
    media_provider_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

    created_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    updated_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[str] = mapped_column(String(32))
    updated_at: Mapped[str] = mapped_column(String(32))

    # 关系
    project: Mapped["Project | None"] = relationship("Project", back_populates="jobs")


class Draft(Base):
    """草稿表：独立实体，有唯一标识和版本管理。
    
    草稿版本管理：
    - 版本号格式：年月日时分秒（如 20260907143025）
    - 同一草稿同一秒内只能保存一次（防止版本冲突）
    - 历史版本不可变，可随时还原
    """
    __tablename__ = "drafts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    draft_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    project_id: Mapped[str] = mapped_column(String(64), ForeignKey("projects.project_id"), index=True)
    task_id: Mapped[str | None] = mapped_column(String(64), nullable=True)  # 生成此草稿的草稿引擎任务标识
    current_version: Mapped[str | None] = mapped_column(String(32), nullable=True)  # 当前版本号（年月日时分秒格式）
    draft_path: Mapped[str | None] = mapped_column(String(512), nullable=True)  # 与 contracts 对齐：草稿路径
    created_at: Mapped[str] = mapped_column(String(32))
    updated_at: Mapped[str | None] = mapped_column(String(32), nullable=True)

    # 关系
    project: Mapped["Project"] = relationship("Project", back_populates="drafts")
    versions: Mapped[list["DraftVersion"]] = relationship("DraftVersion", back_populates="draft", lazy="dynamic")


class DraftVersion(Base):
    """草稿版本表：记录草稿的每个版本。
    
    版本号格式：年月日时分秒（如 20260907143025）
    同一草稿同一秒内只能保存一次（防止版本冲突）
    """
    __tablename__ = "draft_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    draft_id: Mapped[str] = mapped_column(String(64), ForeignKey("drafts.draft_id"), index=True)
    version: Mapped[str] = mapped_column(String(32))  # 版本号（年月日时分秒格式）
    content: Mapped[str] = mapped_column(Text)  # 该版本的 Markdown 内容
    task_id: Mapped[str | None] = mapped_column(String(64), nullable=True)  # 生成任务（哪个草稿引擎任务创建的）
    draft_path: Mapped[str | None] = mapped_column(String(512), nullable=True)  # 草稿文件路径
    created_at: Mapped[str] = mapped_column(String(32))

    # 关系
    draft: Mapped["Draft"] = relationship("Draft", back_populates="versions")


class Presentation(Base):
    """演示文件表：记录输出引擎任务生成的最终展示文件。"""
    __tablename__ = "presentations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    presentation_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    project_id: Mapped[str] = mapped_column(String(64), ForeignKey("projects.project_id"), index=True)
    task_id: Mapped[str] = mapped_column(String(64))  # 生成此文件的输出引擎任务标识
    file_name: Mapped[str] = mapped_column(String(255))  # 与 contracts 对齐：文件名称
    file_format: Mapped[str] = mapped_column(String(16))  # 与 contracts 对齐：文件格式（pptx/html）
    file_path: Mapped[str] = mapped_column(String(512))  # 与 contracts 对齐：文件路径
    created_at: Mapped[str] = mapped_column(String(32))

    # 关系
    project: Mapped["Project"] = relationship("Project", back_populates="presentations")


class SubPresentation(Base):
    """子演示文件表：演示文件逐页修改后另存的新版本（可分叉的版本树）。

    - presentation_id：归属的根演示文件（多对一，版本树的根）
    - parent_sub_presentation_id：改自哪个版本——NULL=直接改自根演示文件，
      非空=改自另一个子演示文件（同一父可有多个子 → 分叉）
    - task_id：产生它的那次修改任务（revise）；逐页预览/再编辑靠它定位自己的 job 目录
    - project_id：冗余一份，供按项目级联删除与隔离推导（经"子→演示文件→项目"，仍不单独存归属主体）

    新表：由 `Base.metadata.create_all` 直接建，无需 _MIGRATIONS 条目、不升 SCHEMA_VERSION（ADR-023）。
    """
    __tablename__ = "sub_presentations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sub_presentation_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    presentation_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("presentations.presentation_id"), index=True)
    parent_sub_presentation_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("sub_presentations.sub_presentation_id"), nullable=True, index=True)
    project_id: Mapped[str] = mapped_column(String(64), ForeignKey("projects.project_id"), index=True)
    task_id: Mapped[str] = mapped_column(String(64))  # 产生此子文件的修改任务（revise）标识
    file_name: Mapped[str] = mapped_column(String(255))  # 项目名称_保存时刻时间戳
    file_format: Mapped[str] = mapped_column(String(16))  # pptx/html，与根一致
    file_path: Mapped[str] = mapped_column(String(512))  # 该修改任务 job 目录下的成品路径
    created_at: Mapped[str] = mapped_column(String(32))


class User(Base):
    """用户表：权限判定与数据归属的主体（用户系统 v0.8）。

    角色三值枚举 manager/vip/normal；状态 enabled/disabled（禁用只挡登录、保留数据）。
    密码仅存哈希（见 core/passwords.py），任何响应不得回显。
    内置唯一管理员账号 manager 由 bootstrap 播种，不可被增删改接口触碰。
    """
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)  # 登录凭据，创建后不可改
    nickname: Mapped[str] = mapped_column(String(255), default="")  # 展示名，缺省同 username
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    role: Mapped[str] = mapped_column(String(16), default="normal", index=True)  # manager|vip|normal
    status: Mapped[str] = mapped_column(String(16), default="enabled")  # enabled|disabled
    password_hash: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[str] = mapped_column(String(32))
    updated_at: Mapped[str] = mapped_column(String(32))
    # 最后一次访问时间（该用户会话内每次请求刷新；落库有 60 秒节流，见 core/auth.py）。
    # 可空：从未登录过为 NULL。与 last_login_at 的区别见契约 User 两字段说明。
    last_access_at: Mapped[str | None] = mapped_column(String(32), nullable=True)


class UserSession(Base):
    """登录会话表：session_id（httpOnly Cookie 承载）→ 用户，服务端可即时失效。

    访客身份不建表——访客令牌直接记在 projects.visitor_id 上，登录后按该令牌并入。
    """
    __tablename__ = "user_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    user_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.user_id"), index=True)
    created_at: Mapped[str] = mapped_column(String(32))
    expires_at: Mapped[str] = mapped_column(String(32), index=True)


class UserSetting(Base):
    """用户偏好表：与用户 1 对 1，存 JSON 单列（对齐 token_usage 的单列取舍，加字段不改表）。"""
    __tablename__ = "user_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.user_id"), unique=True, index=True)
    prefs: Mapped[str] = mapped_column(Text, default="{}")  # {default_engine, default_pages, auto_save}
    updated_at: Mapped[str] = mapped_column(String(32))


class SystemSetting(Base):
    """系统设置覆盖值（ADR-020）：全实例共享、运行期可改、仅管理员。

    **只存覆盖，不存默认**——表里没有的键即表示走环境变量/内置默认。
    好处是"恢复默认"就是删掉这一行，语义上没有"存了个等于默认的值"这种歧义。

    一行一项（不是整包 JSON）：单项可审计、可单独回落、加设置项不改表。
    代价是表更"碎"，所以配 updated_by/updated_at 留下改动痕迹。

    关于 secret：值在本表里是**明文**存储。它是生效值的原文，必须能原样落到 agent 的
    配置文件（ADR-032 之后由渲染器写入，不再是注入子进程环境变量），所以不能哈希；
    本系统没有 KMS，做可逆加密只是把明文换个地方放，属自欺。
    边界是：明文永不出接口（GET 只回 masked）、不落日志、库文件权限随数据卷保护。
    """
    __tablename__ = "system_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    key: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    value: Mapped[str] = mapped_column(Text)  # JSON 编码后的单项值
    updated_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    updated_at: Mapped[str] = mapped_column(String(32))


class AgentProvider(Base):
    """供应商档案（ADR-032）：一套可复用的 agent 接入配置，仅管理员可见。

    为什么不塞进 `system_settings`：那张表的语义是"一行一个覆盖值、删行即回落默认"，
    而档案有"新建/改名/删除/列出多套"的实体语义，混在一起既分不开审计，
    又要在运行时动态编键名（绕过设置项注册表）。

    **"当前哪套生效"只有这一个真源**：`is_active`。系统设置里不再另放一个
    "生效档案 id"的键——两处各存一份迟早漂（ADR-020 后果 1 点名的病）。
    同一 agent 同时最多一行为真，这件事**不靠服务层纪律**，由下面的部分唯一索引
    在库层面掐死：第二条并发激活会直接撞索引报错，而不是静默变成"两套都在生效"。

    `values` 存 JSON 文本（字段名 → 值），字段清单的唯一权威是
    `core/agent_registry.py`；本表不猜字段名，渲染器按注册表遍历。
    secret 字段在本表里同样是明文，边界与 SystemSetting 一致：不出接口、不落日志。
    """
    __tablename__ = "agent_providers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    provider_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    agent_id: Mapped[str] = mapped_column(String(64), index=True)
    name: Mapped[str] = mapped_column(String(120))
    values: Mapped[str] = mapped_column(Text, default="{}")  # JSON：字段名 → 值
    is_active: Mapped[int] = mapped_column(Integer, default=0)  # 0|1，见上面的部分唯一索引
    # 该模型来源的积分余额（ADR-036），内部单位「微积分」整数（1 积分 = 100 万微积分）。
    # NULL = 未配置该来源额度 → 不受来源闸限制（沿用 ADR-016 空值≠0 精神，避免存量来源默认 0 锁死全站）；
    # 管理员在积分页填了数值后才按数值扣减，扣到 ≤0 拦下走这套来源的任务。
    # 迁移走 _MIGRATIONS 补列（可空，不升 SCHEMA_VERSION）。
    credit_balance: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[str] = mapped_column(String(32))
    updated_at: Mapped[str] = mapped_column(String(32))
    updated_by: Mapped[str | None] = mapped_column(String(64), nullable=True)

    __table_args__ = (
        Index(
            "uq_agent_providers_one_active",
            "agent_id",
            unique=True,
            sqlite_where=text("is_active = 1"),
        ),
    )


class CreditAccount(Base):
    """身份积分账户（ADR-036）：用户与访客共用一张表，按身份自动建行。

    - subject_id：登录用户=user_id；未登录访客=visitor_id。两族 id 命名空间天然不撞
      （user_id 是 uuid4 hex、visitor_id 是 token_urlsafe），故单列唯一即可。
    - subject_kind：user | visitor，仅作展示与统计标记，不参与扣费判定。
    - balance：内部单位「微积分」整数（1 积分 = 100 万微积分），可为负（最后一条任务透支）。
      扣分量恰等于任务 total_tokens（1 微积分 = 1 token，见 ADR-036 决策六）。
      刻意不用浮点：余额会被反复加减，浮点累加会漂；整数无此问题。

    不往 users 表塞假访客账号——访客只在积分账本里有行，登录体系不受污染。
    新表：由 create_all 直接建，无需 _MIGRATIONS、不升 SCHEMA_VERSION。
    """
    __tablename__ = "credit_accounts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    subject_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    subject_kind: Mapped[str] = mapped_column(String(16), default="user")  # user|visitor
    balance: Mapped[int] = mapped_column(Integer, default=0)  # 微积分，可负
    created_at: Mapped[str] = mapped_column(String(32))
    updated_at: Mapped[str] = mapped_column(String(32))


class CreditTransaction(Base):
    """积分变动流水（ADR-036）：一笔任务扣费/一次管理员充扣/一次访客并入都留一行。

    - scope：identity（动的是某身份余额）| provider（动的是某模型来源池）。
      一条消耗任务会产生两行：一行扣身份、一行扣来源，各自 balance_after 独立快照。
    - amount：微积分，扣为负、充为正。
    - reason：consume(生成/修改/重试合一，细分靠 task_type)/recharge/deduct/merge/usage_unrecorded。
    - 未记录用量（token_usage 为 NULL）不扣费，但仍写一行 amount=0、reason=usage_unrecorded 做证据，
      与 ADR-016"未记录不是 0"同源——让人看得见"这条跑过但没计量"，而不是凭空消失。
    - 消耗来源可核对（ADR-036 2026-12-01）：consume 行另记 engine（引擎注册名）、token_usage
      （用量 JSON 快照，与 jobs.token_usage 同形态）、rate（计费口径标识）。这三列是 v0.8.0
      之后加的，老库靠 _MIGRATIONS["credit_transactions"] 补列（表本身仍由 create_all 建）。
    """
    __tablename__ = "credit_transactions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    subject_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    subject_kind: Mapped[str | None] = mapped_column(String(16), nullable=True)
    provider_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    scope: Mapped[str] = mapped_column(String(16))  # identity|provider
    job_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    task_type: Mapped[str | None] = mapped_column(String(16), nullable=True)  # draft/output/revise
    engine: Mapped[str | None] = mapped_column(String(64), nullable=True)  # 引擎注册名（仅 consume 行）
    token_usage: Mapped[str | None] = mapped_column(Text, nullable=True)  # 用量 JSON 快照（仅 consume 行）
    rate: Mapped[str | None] = mapped_column(String(64), nullable=True)  # 计费口径标识，如 1_credit_per_1e6_tokens
    amount: Mapped[int] = mapped_column(Integer, default=0)  # 微积分
    reason: Mapped[str] = mapped_column(String(24))
    balance_after: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 该池变动后快照，来源未配置时为 NULL
    operator_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[str] = mapped_column(String(32))


def make_engine(database_url: str):
    """根据连接串创建 SQLAlchemy 引擎（SQLite 需 check_same_thread=False）。"""
    connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    return create_engine(database_url, connect_args=connect_args)


def make_session_factory(engine):
    """创建会话工厂（每次请求拿一个 session 操作数据库）。"""
    return sessionmaker(bind=engine, expire_on_commit=False)
