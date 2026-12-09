# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 项目速览

AstrBot 插件 `astrbot_plugin_emojis`：根据 `@机器人 指令@目标用户` 的格式，调用桑帛云 API（`api.lolimi.cn`）制作表情包并回传图片。代码量极小（两个 Python 文件约 150 行），**配置即代码**：指令集合完全由 `api_config.json` 驱动。

> 详细的项目约定（提交规范、GPG 签名、编码规范、CNB 流水线、记忆库等）见仓库根目录 **`AGENTS.md`**，那是权威规范来源，本文件不重复其全文。

## 常用命令

```bash
# 安装运行依赖（唯一依赖：aiohttp）
pip install -r requirements.txt

# 提交前必跑（AGENTS.md 1.4 强制要求）：pre-commit（ruff lint + format + 基础检查）
pre-commit run --all-files

# GPG 签名环境初始化（commit 前必须执行一次，AGENTS.md 1.5 强制要求）
bash install_gpg_keys.sh
git commit -S -- <files>
git log --show-signature   # 确认签名落在个人密钥上

# 本地联调：把插件目录放进 AstrBot 的 data/plugins/astrbot_plugin_emojis/ 即可运行，无需任何配置

# 冒烟测试 + 覆盖率（conftest 注入 AstrBot API 桩，无需真实宿主）
pip install -r requirements.txt -r requirements-dev.txt
python -m tests.run_coverage
```

冒烟测试（`tests/test_smoke.py`）覆盖配置加载、At 解析、HTTP 回包、命令注册四大契约；`tests/conftest.py` 注入 AstrBot API 桩（桩的导出清单以 AstrBot 上游 `astrbot/api/all.py` 为准）。验证方式：pre-commit 的 ruff 检查 + 冒烟测试 + 在 AstrBot 环境实际发消息验证指令链路。

## 架构与数据流

```
用户消息 "拍@xxx"
  └─ main.py: Emojis(Star)
       ├─ @filter.command 动态注册（模块导入时按 api_config.json 的键生成全部 handler）
       └─ _handle_emoji(event, command_name)
            ├─ emoji.parse_target(event)   # At 组件解析；@到机器人自己 → 随机回 self_text 语料并返回 None
            └─ emoji.fetch_image(ids, command_name)
                 ├─ load_api_config()      # 每次调用热读取 api_config.json（改 JSON 无需重启）
                 ├─ GET https://api.lolimi.cn/API/face_xxx/api.php?QQ=<QQ号>
                 └─ MessageChain(Image.fromBytes(binary)) 回包；HTTP 错误统一转中文 Plain 提示
```

关键文件：

| 文件 | 职责 |
| --- | --- |
| `main.py` | `Emojis(Star)` 插件类；`_create_emoji_handler` 工厂按 JSON 键动态注册命令 handler；`表情包` 指令列出全部指令 |
| `emoji.py` | `parse_target`（At 解析 + 自我防御）、`fetch_image`（桑帛云 HTTP 调用，错误转中文回包）、`self_text`（15 条卖萌语料） |
| `api_config.json` | 指令→URL 映射表（当前 16 个指令），是命令清单的**唯一事实来源**；新增指令只改此文件，代码零改动 |

> 细节（目录结构、指令全集、CI/CD 要点）见 AGENTS.md §10 与 §4。

## 修改时的注意点

- **新增指令**：只需往 `api_config.json` 加键值对（如 `"捏": "https://api.lolimi.cn/API/face_xxx/api.php"`），`EMOJI_COMMANDS` 和命令注册在启动时自动同步；代码里不要硬编码指令列表。
- **热更新语义**：`fetch_image` 每次调用都重新读 JSON，因此生产环境改 JSON 即生效；`main.py` 的 `EMOJI_COMMANDS` 是启动时一次性加载，改 JSON 后需重启才反映到 `表情包` 帮助指令——两者长度不一致属预期，不要「修」。
- **错误处理契约**：`fetch_image` / `parse_target` 永不抛异常给调用方，一律构造 `MessageChain` 回中文提示；改这两个函数时保持此契约。
- **改源码前先查 AstrBot 上游源码（强制）**：任何修改 `main.py` / `emoji.py` 源码的任务（不限 AstrBot API 调用，也包括语法、异步生成器、返回值真值语义等），动手前必须先查 AstrBot 上游源码（`AstrBot/` 目录已在本机克隆，重点看 `astrbot/core/platform/astr_message_event.py`、`astrbot/core/message/message_event_result.py`、`astrbot/api/`），以源码契约为唯一事实，严禁凭记忆或通用经验盲猜；不查源码直接改代码属于违规（AGENTS.md 3.6）。
- **无状态**：插件无对话历史、无 LLM、无配置项（`_conf_schema.json` 为空），不引入这些依赖。
- **提交必须是中文**（Angular 格式 `type(scope): subject`，AGENTS.md 1.1–1.3）；`docs`/`chore` 等提交同样走 pre-commit 与签名流程。
- **CNB 推送约束**：禁止直接 push 主分支，走 PR。`.cnb.yml` 的 `main: push` 事件是 git-sync 镜像同步（`force: true`）；由于存在这个同步 stage，按 AGENTS.md §3.5 **必须在 GitHub 镜像仓库创建完全一致的 PR**（同名、同分支、同内容），双侧 PR 一次建齐，不建 GitHub PR 则双端不同步。
- **双侧 PR 程序化创建**：CNB 侧 `POST https://api.cnb.cool/{group}/{repo}/-/pulls`（Bearer `$CNB_TOKEN`），**必须同时带 `Content-Type` 与 `Accept: application/vnd.cnb.api+json` 双头**，只带 Content-Type 会 406；GitHub 侧用 `gh pr create`。误建可用 PATCH 修正。详见 AGENTS.md §3.5。
- **链上存证**：README 表 + `DEPOSIT.md` 记录蚂蚁链存证，改动版本时需按其流程另存证。
- **导入路径大小写陷阱**：`main.py:6` 导入 `data.plugins.astrbot_plugin_emoji`（单数），而插件注册名/仓库名是 `astrbot_plugin_emojis`（复数）——本地联调解压时目录名必须保持单数，否则模块导入失败；这是上游遗留，不要「顺手统一」。
- **两套 CI 别混淆**：`.cnb.yml` 是 CNB 云端流水线（dev 工作区 + push 镜像同步）；`.github/workflows/`（trufflehog、CodeQL 等）仅作用于 GitHub 镜像仓库，排查流水线问题时先确认改的是哪一侧。

## 任务收尾记忆纪律（每次任务必做）

**每次任务收尾时，自动判断本轮是否产出「跨会话仍成立」的记忆，需要则写入记忆库**（AGENTS.md §9.2 的收尾启发式；本地环境即 OpenViking 记忆库，经 `mcp__openviking__write`/`search` 读写）：

- **要存**：跨会话成立的踩坑结论、调试路径。平台约定、用户长期偏好、可复用手法。
- **不存**：逐次流水、命令日志、本次 PR 上下文、只在本仓库成立的临时信息（放 `meta_data`）。
- **已有归属不重复**：AGENTS.md / git 提交 / `.cnb.yml` 已记录的内容/skills 的仓库文档已覆盖的，不进记忆库。
- **每次只补新增的判断**：上轮刚判过的结论不重复判；收尾时简单汇报「本轮新增 / 未新增（判断依据一句）」，用户可否决。
