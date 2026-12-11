# agent-temp-mail 📬

**给智能体一个一次性邮箱，自己接验证码。**

智能体填注册表填到一半，卡在「请输入邮箱验证码」——它没有邮箱，只能停下来喊你。
装上这个 skill，它自己生成临时邮箱、自己等信、自己把验证码抠出来填进去，全程不用你插手。

```bash
npx skills add erick-hj010/agent-temp-mail
```

装到 Muse / Codex / Gemini CLI / OpenCode 等支持 skill 的智能体，一行搞定。
纯 Python 标准库，零依赖，免注册、免 API key、免费。

## 怎么用

智能体自己会调，你也可以手动跑：

```bash
python3 scripts/tempmail.py new     # 生成邮箱，输出地址
# 把地址填进注册/测试表单
python3 scripts/tempmail.py otp     # 等信，输出验证码（和/或激活链接）
python3 scripts/tempmail.py wait    # 等任意一封信，输出全文
```

- 中英文验证码都认：`您的验证码是 483920`、`Your code is 720 155`、Magic Link 都能抠
- 三个免费源自动故障切换，一个挂了自动换下一个
- 邮箱凭据只存本机 `~/.cache/agent-temp-mail/`（600 权限），不进仓库

## 源表（2026-12-11 实测）

| 源 | 隐私 | 说明 |
|---|---|---|
| mail.tm | 私有账号，密码保护 | 首选，建箱约 3 秒 |
| Guerrilla Mail | 会话令牌邮箱 | 备选 |
| tempmail.plus | **公开邮箱**，知道地址谁都能看 | 最后兜底，别收敏感信 |

## 适用 / 不适用

✅ 适用：自测自己产品的注册/登录/Auth 流程、领开发沙盒、E2E 测试、中小站注册试用
❌ 不适用：大站注册（临时域名常被拉黑，诚实说）、真实账号的密码找回、任何敏感邮件

邮件经第三方临时邮箱服务中转，别拿它收你不想公开的东西。

## 许可证

MIT
