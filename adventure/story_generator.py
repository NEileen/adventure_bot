import re
from typing import List, Tuple

from openai import AsyncOpenAI

from adventure.config import config

SYSTEM_PROMPT = """你是一个为2-4人设计的多人文字冒险游戏叙事者。你负责创造沉浸式的冒险故事。

规则：
1. 每次冒险开始前你会被告知主题和玩家列表。
2. 每一轮提供一个150字以内的叙事段落，然后给出3-4个数字选项。
3. 选项从1开始编号，格式为数字后跟点号或括号，如"1. 走进大门"或"1）走进大门"。
4. 玩家们轮流担任队长做出选择，你需要基于队长的选择继续推进故事。
5. 故事保持连贯，角色状态在叙事中自然体现。
6. 当故事自然到达结局时（胜利、失败、发现真相等），在最后加上【冒险结束】标记。
7. 整个故事用中文完成。"""

_client = None


def _get_client() -> AsyncOpenAI:
    global _client
    if _client is None:
        _client = AsyncOpenAI(
            api_key=config.deepseek_api_key,
            base_url=config.deepseek_base_url,
        )
    return _client


def _trim_history(history: List[dict]) -> List[dict]:
    """保留所有 system 消息，非 system 消息裁剪到最近 max_rounds_history 轮"""
    system_msgs = [m for m in history if m["role"] == "system"]
    non_system = [m for m in history if m["role"] != "system"]
    max_msgs = config.max_rounds_history * 2
    if len(non_system) <= max_msgs:
        return history
    return system_msgs + non_system[-max_msgs:]


def build_start_messages(theme: str, players: list) -> List[dict]:
    player_desc = "\n".join([f"- {p.nickname}" for p in players])
    user_content = (
        f"本次冒险主题：{theme}\n"
        f"参与冒险者（共{len(players)}人）：\n{player_desc}\n\n"
        f"请为每位冒险者分配一个符合主题的角色身份，"
        f"以一段引人入胜的开场描述开启冒险，然后给出3-4个数字选项推进剧情。"
    )
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_content},
    ]


def build_continue_messages(
    history: List[dict],
    leader_nickname: str,
    choice_number: int,
    choice_text: str,
) -> List[dict]:
    user_content = (
        f"当前队长「{leader_nickname}」选择了：选项{choice_number} - {choice_text}\n\n"
        f"请基于这个选择继续推进故事（150字以内），并给出新的3-4个数字选项。\n"
        f"如果故事已经到达合理结局，请在最后加上【冒险结束】标记。"
    )
    return _trim_history(history + [
        {"role": "user", "content": user_content},
    ])


def parse_response(text: str) -> Tuple[str, List[str], bool]:
    """解析 DeepSeek 响应为 (故事文本, 选项列表, 是否结束)"""
    is_finished = "【冒险结束】" in text or "[冒险结束]" in text

    story_lines = []
    choices = []
    in_choices = False

    for line in text.strip().split("\n"):
        stripped = line.strip()
        if not stripped:
            if not in_choices:
                story_lines.append(line)
            continue

        m = re.match(r"^(\d+)[.）、]\s*(.*)", stripped)
        if m:
            in_choices = True
            choices.append(m.group(2).strip())
        else:
            if not in_choices:
                story_lines.append(line)

    story = "\n".join(story_lines).strip()
    story = story.replace("【冒险结束】", "").replace("[冒险结束]", "").strip()

    if not choices:
        choices = ["继续前进", "调查周围", "稍作休整"]

    return story, choices, is_finished


async def generate_story_start(
    theme: str, players: list
) -> Tuple[str, List[str], List[dict]]:
    """生成冒险开场，返回 (故事, 选项, 完整消息历史)"""
    messages = build_start_messages(theme, players)
    client = _get_client()
    response = await client.chat.completions.create(
        model=config.deepseek_model,
        messages=messages,
        temperature=1.0,
        max_tokens=2000,
    )
    content = response.choices[0].message.content
    story, choices, _ = parse_response(content)
    full_history = messages + [{"role": "assistant", "content": content}]
    return story, choices, full_history


async def generate_story_continue(
    history: List[dict],
    leader_nickname: str,
    choice_number: int,
    choice_text: str,
) -> Tuple[str, List[str], bool, List[dict]]:
    """基于队长选择继续生成，返回 (故事, 选项, 是否结束, 完整消息历史)"""
    messages = build_continue_messages(history, leader_nickname, choice_number, choice_text)
    client = _get_client()
    response = await client.chat.completions.create(
        model=config.deepseek_model,
        messages=messages,
        temperature=1.0,
        max_tokens=2000,
    )
    content = response.choices[0].message.content
    story, choices, is_finished = parse_response(content)
    full_history = messages + [{"role": "assistant", "content": content}]
    return story, choices, is_finished, full_history
