# VRMax

基于 Unity / 团结引擎的 VR 项目，使用 URP、XR Interaction Toolkit、OpenXR 与 PICO XR SDK，主要面向 PICO 一体机与 PC VR。

仓库地址：<https://github.com/tmx100/first>

> 编辑器版本：**2022.3.62t15**（团结引擎 1.10.3），见 `ProjectSettings/ProjectVersion.txt`。

---

## 环境要求

- Unity Hub + 编辑器 2022.3.62t15（或团结引擎 1.10.3）
- Git（资源较多，建议安装 Git LFS 以便后续接入大文件）
- 目标平台 SDK：PICO Unity Integration SDK、PICO Live Preview、OpenXR

## 打开项目

```bash
git clone git@github.com:tmx100/first.git
cd first
```

用 Unity Hub 的「添加」选择仓库根目录，编辑器版本按 `ProjectSettings/ProjectVersion.txt` 安装即可。首次打开会按 `Packages/manifest.json` 解析依赖。

## ⚠️ 本地包依赖（重要）

`Packages/manifest.json` 目前包含三个 `file:` 形式的绝对路径引用，只在原开发机上有效：

| 包 | 本机路径 |
|---|---|
| `com.coplaydev.unity-mcp` | `F:/tmx-downloads/unity/unity-mcp-beta/MCPForUnity` |
| `com.unity.pico.livepreview` | `F:/tmx-downloads/unity/Unity Live Preview Plugin-1.0.5-20250211` |
| `com.unity.xr.picoxr` | `F:/tmx-downloads/unity/PICO-Unity-Integration-SDK-release_2.5.0` |

其他机器打开项目前，需要把这些路径改成自己的本地路径，或改用对应的包版本。**请不要把新的本机绝对路径提交进仓库。** CI 会对此给出警告。

## 目录约定

| 路径 | 说明 |
|---|---|
| `Assets/` | 场景、脚本、材质、资源及对应的 `.meta` 文件（**必须一起提交**） |
| `ProjectSettings/` | 项目设置（含编辑器版本） |
| `Packages/manifest.json` | 包依赖清单 |
| `Library/`、`Temp/`、`Logs/`、`UserSettings/`、`Build(s)/` | 本地生成物，已被 `.gitignore` 排除 |

移动或重命名资源请在 Unity 编辑器内操作，确保 `.meta` 文件同步更新。

---

## GitHub 协作指南

### 分支策略

- `main`：默认分支，保持可直接打开运行的状态，不直接堆积零散提交。
- 功能/修复分支：`feat/<主题>`、`fix/<问题>`、`docs/<主题>`、`chore/<主题>`。
- 命名使用小写英文与连字符，例如 `feat/xr-interaction`。

### 提交信息规范

采用 Conventional Commits：`feat:`（新功能）、`fix:`（修复）、`docs:`（文档）、`chore:`（维护）、`ci:`（工作流）、`refactor:` / `test:` / `perf:`。

示例：`fix: 修正 PICO 场景中的交互射线偏移`

### Issue 反馈

- 使用「Bug 反馈」或「功能请求」模板，填写 Unity 版本、目标平台（编辑器 / PICO / PC VR）、场景路径与复现步骤。
- 涉及资源或场景问题时请附截图与 Console 日志，注意移除账号、密钥等敏感信息。
- 常用标签：`bug`、`enhancement`、`documentation`、`question`。
- 安全问题请通过 GitHub Security Advisory 私下报告，不要公开 Issue。

### Pull Request 流程

1. 从最新 `main` 创建分支，一个 PR 只做一件事。
2. 按 PR 模板填写变更说明、验证方式（编辑器 / 真机）。
3. 确认 `.meta` 文件齐全、无丢失引用、无本机绝对路径、无生成目录。
4. 等 `配置校验` 和 `CI` 检查通过后再合并，建议 Squash merge。

---

## 自动化工作流

| 工作流 | 触发条件 | 作用 | 是否需要 Secret |
|---|---|---|---|
| `.github/workflows/config-check.yml` | push 到 `main`、PR、手动 | 校验 Unity 必需文件与所有 YAML 语法 | 否 |
| `.github/workflows/ci.yml` | push 到 `main`、PR、手动 | 校验编辑器版本文件、`.meta` 完整性；对本地包路径给出警告 | 否 |

当前未配置 Unity 许可证，因此没有自动打包工作流。若后续需要云端构建，可在仓库 Secrets 中添加 `UNITY_LICENSE` 后再接入 Unity Build 工作流。

---

## 其他

- `.gitignore` 基于项目原有 `ignore.conf` 整理，并补充了密钥与系统文件规则。
- 仓库中保留了早期测试文件 `second`、`txt`，未做删除。
