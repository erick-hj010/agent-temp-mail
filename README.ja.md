# agent-temp-mail 📬

[中文](README.md) · [English](README.en.md)

**AI コーディングエージェント向け、設定不要の Auth E2E テスト受信箱。**

> ⚠️ 自作アプリの Dev/Staging テスト専用です。第三者の不正利用対策を回避できる保証はありません（使い捨てドメインは拒否されることがあります）。本番データや機密情報は絶対に受信しないでください。フォールバックの tempmail.plus は**公開受信箱**です。ローカル SMTP には Mailpit/Inbucket を使い、Supabase/Clerk/Resend など外部配信メールのテストにのみ本ツールを使ってください。

エージェントがSupabase Auth / Clerk / Resend などのホスト型メール配信を使う登録・ログインを実装し、Playwright / Staging E2E を実行すると、「メールの認証コードを確認してください」で止まることがあります。ローカル受信ツールでは公開メールを受け取れず、手作業でコードを転記する必要があるためです。

このスキルを導入すると、テスト用受信箱の作成、受信待ち、コード抽出まで自動で行います。

```bash
npx skills add erick-hj010/agent-temp-mail
```

Muse / Claude Code / Codex / Cursor / Gemini CLI / OpenCode など、スキル対応エージェントで利用できます。Python 3.7+ 標準ライブラリのみ。依存関係、登録、API キー不要、無料です。

![ターミナルデモ（実際の CLI 出力テキストを描画した模擬画像、録画ではありません）](assets/demo.gif)

*画像は模擬表示です。出力テキストは実際の CLI と同じです。*

## 使い方

エージェントから呼び出せます。手動実行もできます。

```bash
python3 scripts/tempmail.py new              # 生成测试邮箱，输出地址
# 把地址填进你自己应用的注册/测试表单
python3 scripts/tempmail.py otp              # 等信，输出验证码（和/或激活链接）
python3 scripts/tempmail.py wait             # 未読メールを待ち、全文を表示（--fresh で既読を再取得）
```

- 中国語・英語のコード、`您的验证码是 483920` や `Your code is 720 155` のような空白入りコード、Magic Link を抽出します。抽出はヒューリスティックです。コードの文脈が見つからない場合は本文中の最初の 6 桁数字にフォールバックするため、注文番号などを誤抽出する可能性があります。結果は候補であり正確さは保証されません。不安な場合は `wait --fresh` で全文を確認してください。
- 検証済みの無料プロバイダーを自動切替します。非公開の mail.tm を優先し、公開の tempmail.plus は `[WARNING: PUBLIC INBOX]` と明示して予備に使います。
- `--session a` / `--session b` で受信箱を分離できます。複数エージェントや「A を登録 → B を招待」のテストに便利です。
- `--json` は構造化出力を返します（引数エラーも stdout の `{"error": ...}`、終了コード 2）。`new/otp/wait/address/list/clean` に対応します。直近 10 通のみ確認し、ページ送りはありません。
- `--private-only` は公開受信箱への切替を禁止します。`otp/wait --fresh` は既読メールを再取得します（既定では古いコードを再表示しません）。`list` はメール一覧、`clean` はセッション状態を削除します。
- 認証情報はローカルの `~/.cache/agent-temp-mail/` に保存します（ディレクトリ 700、ファイル 600、原子的書込み）。`XDG_CACHE_HOME` / `AGENT_TEMP_MAIL_CACHE_DIR` で場所を変更でき、リポジトリには保存しません。
- レート制限、拒否、タイムアウトを区別し、次の対応を表示します。

## Mailpit ではだめ？

完全にローカルな SMTP フローでは、Mailpit / MailHog が適切です。一方、Supabase Auth、Clerk、Resend、AWS SES などのホスト型サービスやリモート Staging の E2E ではメールがインターネット経由で届くため、ローカル受信ツールでは受信できません。Mailosaur や Mailtrap への登録、カード、API キーなしで、その受信経路をテストするためのスキルです。

## プロバイダー状況（2026-12-13 再確認）

| プロバイダー | プライバシー | 説明 |
|---|---|---|
| mail.tm | パスワード保護された非公開アカウント | 優先。受信箱の作成は約 3 秒 |
| tempmail.plus | **公開受信箱**。アドレスを知る人は誰でも閲覧可能 | 最終フォールバック。CLI が警告し、テストデータのみ受信 |

Guerrilla Mail は API の断続的な切断と受信未検証のため v0.2 で削除しました。

無料サービスに SLA はなく、レート制限・API 変更・終了や、送信側による使い捨てドメイン拒否があり得ます。拒否によるタイムアウトの可能性も表示します。`AGENT_TEMP_MAIL_PROVIDER=mail.tm|tempmail.plus` で固定するか、`scripts/tempmail.py` の `PROVIDERS` に `(name, new_fn, msgs_fn)` を追加できます。

## 対象 / 対象外

✅ 対象：自作アプリの Dev/Staging 登録・ログイン・Auth 自動テスト、ホスト型 Auth（Supabase/Clerk/Resend）の公開メール E2E、開発用サンドボックス。

❌ 対象外：第三者商用サイトへの登録（使い捨てドメインが拒否されることがあります）、実アカウントの復旧、本番データ、機密メール。

## ライセンス

MIT
