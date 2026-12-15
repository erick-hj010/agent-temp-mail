# Changelog

## v0.3.5 — 2026-12-15（会话串台 + 详情失败判定）

- **特殊字符会话不再串台**：含特殊字符的会话名（如 `a/b`）状态文件改存 `escaped-sessions/` 子目录、全长 SHA-256 哈希命名；旧的「转义 + 8 位哈希后缀」方案会让 `a/b` 与合法会话 `a_b-<sha256('a/b')[:8]>` 映射同一文件、互相覆盖。**含特殊字符的旧会话需重新跑 `new`**（旧状态文件不迁移）；普通会话名路径不变。`load_state` 原有的 session 名校验保留。
- **tempmail.plus 详情 `result: false` 不再当成功**：列表响应已查（v0.3.x），详情响应补齐——原先会被当空正文并消费该邮件，现抛错与创建探针口径一致。（seen_ids 顺序截断、9 位数字边界已在 v0.3.3 落地，本版不重复改。）
- 测试 56 → 59 项；未联网实测两个提供方。

## v0.3.4 — 2026-12-14（文档边界说明）

- **验证码误提取风险明说**：三语 README + SKILL.md 写明提取为启发式、上下文匹配不到时回退取正文首个六位数字，可能误提取订单号等数字，输出为候选不保证准确，拿不准用 `wait --fresh` 看全文核对。
- **SKILL.md wait 注释口径对齐**：改「等待一封未见邮件」，与默认跳过 seen_ids 的实现一致。

## v0.3.3 — 2026-12-14（第三轮审查修复）

- **验证码不再截断长数字**：上下文匹配后检查数字序列是否继续，长请求编号不再被截成 8 位冒充验证码、抢在真码前面。
- **验证链接不再被实体重复解码破坏**：HTML 转文本只解码一次，`extract()` 不再二次 unescape，`&not_before=` 这类查询参数保持原样。
- **seen_ids 按处理顺序裁剪**：原先按 ID 字典序保留 50 条，新邮件 ID 字典序靠前时会被立即遗忘、重复返回；改按处理顺序保留最近 50 条。
- 测试 53 → 56 项。

## v0.3.2 — 2026-12-14（第二轮审查残留）

- **`--json` 覆盖参数错误**：带 `--json` 时参数错误也走 stdout `{"error": ...}`（退出码 2），不再往 stderr 打 usage；不带 `--json` 行为不变。
- 文档写明只扫描最近 10 封、不翻页（三语 README 与 SKILL.md）。
- 测试 51 → 53 项。

## v0.3.1 — 2026-12-14（审查修复）

- **状态文件写入安全**：临时文件改随机名安全创建（不再跟随符号链接、同 session 并发写不争用），缓存目录每次收紧为 0700、状态文件 0600，原子替换不变。
- **状态校验**：合法 JSON 但类型/字段错误的状态文件给结构化错误，不再抛 traceback。
- **轮询总预算**：`--timeout` 成为整次 `otp`/`wait` 的总预算（单调时钟），HTTP 请求、重试退避与轮询睡眠共享剩余时间；4xx 轮询错误直接失败不空转。
- **非幂等请求不重放**：传输异常只重试 GET，POST 不再自动重发；429 带 `Retry-After` 时交上层处理。
- **`list` 只取元数据**：不再逐封拉正文。
- 新增离线测试套件 `tests/`（51 项）与英文/日文 README。

## v0.3.0 — 2026-12-13（第二轮外部审核后修改）

- **提取修准**：HTML 邮件用标准库 HTMLParser 剥离 `<style>/<script>` 并保留 `<a href>` 链接、做 unescape；排除 CSS 色号 `#123456`、日期误抓与静态图片 URL；补 `/reset-password`、`/signin`、`/invite`、`/callback` 等 Auth 路由。
- **GIF 诚实标注**：README/CHANGELOG 明示演示图为模拟示意（按真实 CLI 输出渲染），非真机录屏。
- **脚本定位与权限**：`tempmail.py` 加可执行权限；SKILL.md 改为基于 SKILL.md 绝对路径推导 `$SKILL_DIR` 调用。
- **故障切换真实化**：tempmail.plus 建箱先真探测 API；HTTP 429 短退避重试；降级公开箱时报首选源失败原因（`--json` 带 `failover_reason`）；新增 `--private-only` 禁止降级公开箱。
- **`--json` 错误结构化**：所有错误走 stdout `{"error": ...}` + exit 1，`new --json` 不再往 stderr 打印人类提示；坏状态文件/非 JSON 响应给明确提示不抛 traceback。
- **不读旧码**：已见邮件 id 持久化，`--fresh` 才重读；列表阶段先按 seen/发件人/主题过滤再拉正文（减 N+1）；超时区分「没收到」与「收到但未匹配」（提示跑 `wait`）。
- 建议改一并落地：`list`/`clean` 命令、`--interval/--timeout` 正数校验、全命令 `--json` schema 统一（session/public/warning）、状态目录尊重 XDG 与环境变量覆盖+原子写入+会话名防碰撞、mail.tm 过滤私有域名、README 首屏压缩边界声明并补 Claude Code/Cursor 与 Python 3.7+ 前提。
- 2026-12-13 实测：mail.tm 建箱/list/otp 超时结构化错误、tempmail.plus 探测建箱均通（本机 IP 未再撞 403）。

## v0.2.0 — 2026-12-11

按外部审核意见改版：定位收窄、砍半成品源、补会话与结构化输出。

- **砍掉 Guerrilla Mail 源**：API 间歇断连、收信未验通——三源里留一个没验通的等于埋 33% 的雷。只留已端到端验通的双源：mail.tm（私有优先）→ tempmail.plus（公开兜底）
- 公开源启用时 CLI 醒目标注 `[WARNING: PUBLIC INBOX]`，`--json` 输出带 `public`/`warning` 字段
- **多邮箱会话** `--session <id>`（别名 `--id`）：状态按会话分文件存，默认会话路径不变、向后兼容；并行智能体/多账号流程不串台
- **`--json` 结构化输出**：`new`/`otp`/`wait`/`address` 全支持
- 话术重定位为「零配置 Auth 端到端测试收件箱」：README/SKILL.md 首屏点名 Supabase Auth / Clerk / Resend / Playwright / Staging E2E 场景，顶部边界声明（仅自建 Dev/Staging、禁收生产数据），新增「为什么不用 Mailpit」一节
- 报错写透：限流（429）/被拒（401/403）/超时/域名被发信方拒收分别提示原因与下一步；预留自定义源扩展口（环境变量 `AGENT_TEMP_MAIL_PROVIDER` 固定源，`PROVIDERS` 列表可追加自建源）
- README 加终端演示 GIF（模拟示意，按真实 CLI 输出文本渲染，非录屏）

## v0.1.0 — 2026-12-11

首版。

- `new` / `otp` / `wait` / `address` 四个子命令，纯 Python 标准库零依赖
- 三个免费免 key 源自动故障切换：mail.tm（私有账号）→ Guerrilla Mail（会话令牌）→ tempmail.plus（公开邮箱，兜底）
- 中英文验证码提取（4–8 位、空格分隔如 `720 155`）+ Magic Link / 激活链接提取
- 状态存 `~/.cache/agent-temp-mail/state.json`（600 权限）
- 已知短板：大站常拉黑临时域名；tempmail.plus 为公开邮箱；单邮箱状态，`new` 覆盖旧箱；Guerrilla API 间歇断连（2026-12-11 实测，脚本带重试，收信未验通，mail.tm 与 tempmail.plus 已端到端验通）
