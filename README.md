# Soup Bot — QQ 群多人文字冒险 + 海龟汤机器人

基于 [NoneBot2](https://github.com/nonebot/nonebot2) + [DeepSeek](https://deepseek.com) 的 QQ 群游戏机器人，支持两大类玩法：

- **冒险模式** — AI 生成的随机主题文字冒险，1~4 人轮流担任队长推进剧情
- **海龟汤模式** — 经典情境猜谜游戏，群友@bot 提问，bot 根据汤底回答 是/不是/是也不是/不重要

## 快速开始

### 1. 环境要求

- Python 3.11+
- [NapCat](https://github.com/NapNeko/NapCatQQ) 或其他 OneBot v11 协议端
- DeepSeek API Key（[platform.deepseek.com](https://platform.deepseek.com)）

### 2. 安装依赖

```bash
pip install nonebot2[fastapi] nonebot-adapter-onebot openai pydantic-settings
```

### 3. 配置

复制 `.env.example` 为 `.env`，填入你的 API Key：

```env
DEEPSEEK_API_KEY=sk-your-key-here
DEEPSEEK_BASE_URL=https://api.deepseek.com/v1
DEEPSEEK_MODEL=deepseek-chat

DRIVER=~fastapi
HOST=127.0.0.1
PORT=8080
```

### 4. 启动 Bot

```bash
python bot.py
```

Bot 启动后会监听反向 WebSocket `ws://127.0.0.1:8080/onebot/v11/ws`。

### 5. 配置 OneBot 客户端（NapCat）

编辑 NapCat 的 `config/onebot11.json`（或 `onebot11_你的QQ号.json`），加入：

```json
{
  "network": {
    "httpServers": [],
    "websocketServers": [],
    "websocketClients": [
      {
        "name": "soup_bot",
        "enable": true,
        "url": "ws://127.0.0.1:8080/onebot/v11/ws",
        "reconnectInterval": 5000
      }
    ]
  }
}
```

注意放在 `websocketClients` 里（这是 NapCat 主动连出的反向 WS），不是 `websocketServers`。

启动 NapCat 后扫码登录即可。

## 玩法一：文字冒险

| 指令 | 说明 |
|---|---|
| `/冒险` | 开新局，随机 10 种主题中选一个 |
| `/加入` | 报名加入冒险（1~4 人） |
| `/退队` | 退出当前冒险 |
| `/状态` | 查看冒险进度、队长、队员 |
| `1` `2` `3` `4` | 当前队长回复数字做出选择 |

**流程：** 发 `/冒险` → 30 秒内 `/加入` 报名 → DeepSeek 生成开场故事和角色 → 队长轮流决策 → 故事推进直到完结

**10 种主题：** 奇幻冒险、科幻未来、武侠江湖、恐怖惊悚、现代悬疑、神话传说、蒸汽朋克、末日废土、赛博朋克、海盗航海

## 玩法二：海龟汤

| 指令 | 说明 |
|---|---|
| `/soup` | 开局，DeepSeek 生成经典海龟汤谜题 |
| `@Bot 你的问题` | 根据汤底回答 是/不是/是也不是/不重要 |
| `@Bot 揭晓` | 直接看答案 |

**限制：** 30 个问题 / 30 分钟，任一耗尽自动揭晓汤底并公布 MVP。

## 一键启动器

`dist/启动冒险Bot.exe` 会自动启动 Bot + NapCat（快速登录 QQ `1783523236`）。如需修改 QQ 号，编辑 `launcher.py` 重新编译：

```bash
pyinstaller --onefile --console --name "启动冒险Bot" launcher.py
```

## 项目结构

```
soup_bot/
├── bot.py                     # NoneBot2 启动入口
├── pyproject.toml             # 项目依赖
├── .env.example               # 配置模板
├── adventure/
│   ├── config.py              # 配置读取
│   ├── models.py              # 冒险模式数据模型
│   ├── game_state.py          # 会话管理器（内存）
│   ├── themes.py              # 主题词库
│   ├── story_generator.py     # DeepSeek 故事引擎
│   └── handlers.py            # 冒险模式事件处理
│   ├── soup_game.py           # 海龟汤游戏逻辑
│   └── soup_handler.py        # 海龟汤事件处理
├── launcher.py                # 一键启动器源码
└── dist/
    └── 启动冒险Bot.exe         # 一键启动器
```

## 技术栈

- [NoneBot2](https://github.com/nonebot/nonebot2) — Python QQ 机器人框架
- [OneBot v11](https://github.com/botuniverse/onebot-11) — QQ 协议适配
- [DeepSeek](https://deepseek.com) — AI 故事生成与推理
- [FastAPI](https://fastapi.tiangolo.com/) + [Uvicorn](https://www.uvicorn.org/) — WebSocket 服务
- [Pydantic](https://docs.pydantic.dev/) — 配置管理
- [PyInstaller](https://pyinstaller.org/) — 打包为 exe
