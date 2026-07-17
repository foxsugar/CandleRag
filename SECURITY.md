# 安全政策

## Supported Versions

我们为 `main` 分支的最新版本提供安全更新。

## 报告漏洞

**请勿在公开 GitHub Issue 中披露安全漏洞。**

请通过以下方式私下报告：

- 邮件：security@example.com（请替换为项目维护者实际邮箱）
- 或在 GitHub 上以 **private vulnerability reporting**（若已启用）提交

报告中请包含：

1. 漏洞类型与影响面；
2. 复现步骤（含环境、配置）；
3. 可能的修复建议（如有）。

我们会在 **72 小时内** 确认收到，并尽快评估与修复；修复发布前会与报告者协调披露时间。

## 安全配置建议

- 生产环境务必通过 `openssl rand -hex 32` 生成 `SECRET_KEY`，不要使用默认值。
- 不要在 `.env` 中提交真实密钥；`.env` 已在 `.gitignore` 中忽略。
- `CORS_ORIGINS` 应填写受信任的前端域名，避免 `*` 用于生产。
- 数据库建议使用专用低权限账号，而非 root。

详见 [docs/deployment.md](docs/deployment.md)。
