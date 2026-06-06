import re
import time
import json
import random
from dataclasses import dataclass, field
from typing import List, Optional, Set, Tuple

from openai import AsyncOpenAI
from adventure.config import config

SOUP_CATEGORIES = [
    "逻辑推理类（基于日常逻辑的反转）",
    "恐怖惊悚类（细思极恐的真相）",
    "情感伦理类（情感驱动的反转）",
    "科幻奇幻类（带有奇幻或科幻设定）",
    "黑色幽默类（荒诞又合理的结局）",
    "历史传说类（基于历史典故或传说）",
]

def _build_generate_prompt():
    cat = random.choice(SOUP_CATEGORIES)
    n = random.randint(1, 999)
    return f"""你是一个海龟汤谜题专家，拥有海量海龟汤题库。

请从以下类别中随机选择一个，然后回忆该类别下一个在中文互联网上广为流传的经典海龟汤谜题：
类别：{cat}
随机种子：{n}

要求：好评率高、逻辑自洽、反转巧妙。

请严格按照以下 JSON 格式回复，不要包含其他内容：
{{
  "surface": "汤面故事（80-150字，一个看似不合常理的情景，只描述现象不解释）",
  "solution": "汤底解释（完整的真相，逻辑严密）",
  "key_elements": ["关键要素1", "关键要素2", "关键要素3", ...]
}}

关键要素是组成汤底的5-8个核心推理点。"""


SYSTEM_PROMPT_ANSWER = """你是一个海龟汤游戏主持人。你必须严格根据汤底判断问题的答案。

可选答案：是 / 不是 / 是也不是 / 不重要

判断规则（严格按此顺序执行）：
1. 用汤底事实判断这个问题。能直接回答「是」或「不是」的，绝不使用「不重要」。
2. 部分正确 → 是也不是
3. 只有汤底中完全没有相关信息时 → 才用「不重要」"""


def _build_answer_messages(surface, solution, revealed_text, question):
    user_content = (
        f"汤面：{surface}\n\n"
        f"汤底：{solution}\n\n"
        f"已揭露的关键要素：\n{revealed_text}\n\n"
        f"玩家问题：{question}\n\n"
        f"请严格按照以下格式输出：\n"
        f"答案：【是/不是/是也不是/不重要】\n"
        f"揭露要素：【要素编号/无】"
    )
    return [
        {"role": "system", "content": SYSTEM_PROMPT_ANSWER},
        {"role": "user", "content": user_content},
    ]


_client = None


def _get_client() -> AsyncOpenAI:
    global _client
    if _client is None:
        _client = AsyncOpenAI(
            api_key=config.deepseek_api_key,
            base_url=config.deepseek_base_url,
        )
    return _client


@dataclass
class SoupQuestion:
    user_id: int
    nickname: str
    question: str
    answer: str
    elements_revealed: List[int]


@dataclass
class SoupSession:
    group_id: int
    surface: str
    solution: str
    key_elements: List[str]
    revealed_elements: Set[int] = field(default_factory=set)
    questions: List[SoupQuestion] = field(default_factory=list)
    status: str = "active"
    created_at: float = 0.0
    start_time: float = 0.0
    max_questions: int = 30
    max_duration: int = 1800

    @property
    def progress(self) -> float:
        if not self.key_elements:
            return 0.0
        return len(self.revealed_elements) / len(self.key_elements)

    @property
    def is_finished(self) -> bool:
        return self.progress >= 0.8 or self.status != "active"

    @property
    def questions_remaining(self) -> int:
        return max(0, self.max_questions - len(self.questions))

    @property
    def time_remaining(self) -> int:
        elapsed = time.time() - self.start_time
        return max(0, int(self.max_duration - elapsed))

    @property
    def is_expired(self) -> bool:
        return self.time_remaining <= 0

    def get_mvp(self) -> Optional[Tuple[str, int, int]]:
        if not self.questions:
            return None
        player_stats: dict = {}
        for q in self.questions:
            if q.nickname not in player_stats:
                player_stats[q.nickname] = {"elements": set(), "count": 0}
            player_stats[q.nickname]["elements"].update(q.elements_revealed)
            player_stats[q.nickname]["count"] += 1

        best_name = max(
            player_stats,
            key=lambda n: (len(player_stats[n]["elements"]), -player_stats[n]["count"]),
        )
        s = player_stats[best_name]
        return best_name, len(s["elements"]), s["count"]


class SoupGameManager:
    def __init__(self):
        self._sessions: dict = {}

    def get_session(self, group_id: int) -> Optional[SoupSession]:
        return self._sessions.get(group_id)

    def has_active(self, group_id: int) -> bool:
        s = self.get_session(group_id)
        return s is not None and s.status == "active"

    def create_session(self, group_id: int, surface: str, solution: str, key_elements: List[str]) -> SoupSession:
        session = SoupSession(
            group_id=group_id,
            surface=surface,
            solution=solution,
            key_elements=key_elements,
            created_at=time.time(),
            start_time=time.time(),
        )
        self._sessions[group_id] = session
        return session

    def remove_session(self, group_id: int):
        self._sessions.pop(group_id, None)


soup_manager = SoupGameManager()


async def generate_puzzle() -> Tuple[str, str, List[str]]:
    client = _get_client()
    response = await client.chat.completions.create(
        model=config.deepseek_model,
        messages=[{"role": "user", "content": _build_generate_prompt()}],
        temperature=0.9,
        max_tokens=2000,
    )
    content = response.choices[0].message.content

    json_match = re.search(r"\{.*\}", content, re.DOTALL)
    if json_match:
        try:
            data = json.loads(json_match.group())
            return data["surface"], data["solution"], data["key_elements"]
        except (json.JSONDecodeError, KeyError):
            pass

    surface = re.search(r"(?:surface|汤面)[：:]\s*(.*?)(?:\n|$)", content)
    solution = re.search(r"(?:solution|汤底)[：:]\s*(.*?)(?:\n|$)", content)
    elements = re.findall(r"\d+[.、]\s*(.*?)(?:\n|$)", content)

    return (
        surface.group(1) if surface else "发生了什么事？",
        solution.group(1) if solution else "这是一个谜题。",
        elements if elements else ["找出真相"],
    )


async def answer_question(
    session: SoupSession, user_id: int, nickname: str, question: str
) -> Tuple[str, List[int]]:
    revealed_text = "、".join(
        [f"{i+1}. {session.key_elements[i]}" for i in sorted(session.revealed_elements)]
    ) if session.revealed_elements else "无"

    messages = _build_answer_messages(
        surface=session.surface,
        solution=session.solution,
        revealed_text=revealed_text,
        question=question,
    )

    client = _get_client()
    response = await client.chat.completions.create(
        model=config.deepseek_model,
        messages=messages,
        temperature=0.1,
        max_tokens=500,
    )
    content = response.choices[0].message.content

    answer = "不重要"
    for ans in ["是也不是", "是", "不是", "不重要"]:
        if ans in content:
            answer = ans
            break

    element_match = re.search(r"揭露要素[：:]\s*([\d,，\s]+|无)", content)
    revealed = []
    if element_match and element_match.group(1).strip() != "无":
        nums = re.findall(r"\d+", element_match.group(1))
        revealed = [int(n) for n in nums]

    q = SoupQuestion(
        user_id=user_id,
        nickname=nickname,
        question=question,
        answer=answer,
        elements_revealed=revealed,
    )
    session.questions.append(q)
    session.revealed_elements.update(revealed)

    return answer, revealed
