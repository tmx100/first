# first

一个用于记录想法与练习协作的轻量仓库。仓库地址：<https://github.com/tmx100/first>

当前内容：`second` 与 `txt` 是两个笔记文件；本 README 说明项目与协作方式。

> 默认分支：`main`；另有试验分支 `jin`。

---

## 本地使用

```bash
git clone https://github.com/tmx100/first.git
cd first
```

查看已有内容：

```bash
cat README.md
cat second
cat txt
```

如果本地目录已存在但尚未关联本仓库：

```bash
git init
git remote add origin https://github.com/tmx100/first.git
git pull origin main
```

---

## GitHub 协作指南

### 分支策略

- `main`：默认分支，保持随时可用；不要直接在上面积累零散提交。
- `jin`：现有试验分支，可用于尝试性改动。
- 新分支按用途命名：`feat/<主题>`、`fix/<问题>`、`docs/<主题>`、`chore/<主题>`。
- 命名使用小写英文与连字符，例如 `feat/readme-collab`。

### 提交信息规范

采用 Conventional Commits，常用前缀：

| 前缀 | 用途 |
|---|---|
| `feat:` | 新增功能或内容 |
| `fix:` | 修复问题 |
| `docs:` | 文档更新 |
| `chore:` | 杂项维护 |
| `ci:` | 工作流调整 |
| `refactor:` / `test:` / `perf:` | 重构 / 测试 / 性能 |

示例：`docs: 补充 GitHub 协作与 Issue/PR 模板说明`

### Issue 反馈

- 优先使用「Bug 反馈」或「功能请求」模板，按提示填写背景、复现步骤、期望结果。
- 涉及仓库内容改动时，请写清原文片段与期望措辞。
- 常用标签：`bug`、`enhancement`、`documentation`、`question`。
- 安全问题请勿公开提交 Issue，应通过 GitHub Security Advisory 私下报告。

### Pull Request 流程

1. 从最新的 `main` 拉取代码，再创建自己的功能分支。
2. 一个 PR 只做一件事，改动尽量小、描述尽量清楚。
3. 按 PR 模板填写：关联 Issue、变更类型、变更说明、验证方式。
4. 提交前自查：无密钥 Token、无大文件、提交信息符合规范。
5. 发起 PR 后等待检查通过；合并建议用 Squash merge，保持主分支历史整洁。

---

## 自动化工作流

| 工作流 | 触发条件 | 作用 | 是否需要 Secret |
|---|---|---|---|
| `.github/workflows/config-check.yml` | push 到 `main`、PR、手动触发 | 检查必需配置文件存在、YAML 语法正确 | 否 |
| `.github/workflows/ci.yml` | push 到 `main`、PR、手动触发 | 识别依赖清单并执行轻量检查；无代码时自动跳过 | 否 |

两个工作流都只申请 `contents: read` 权限，不会写入仓库内容。

---

## 相关配置文件

- `.gitignore`：忽略依赖、构建产物、环境变量与临时文件。
- `.github/ISSUE_TEMPLATE/`：Bug 反馈、功能请求模板与 Issue 入口配置。
- `.github/PULL_REQUEST_TEMPLATE.md`：PR 提交模板。
