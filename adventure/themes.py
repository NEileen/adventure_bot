import random

THEMES = [
    "奇幻冒险",
    "科幻未来",
    "武侠江湖",
    "恐怖惊悚",
    "现代悬疑",
    "神话传说",
    "蒸汽朋克",
    "末日废土",
    "赛博朋克",
    "海盗航海",
]


def get_random_theme() -> str:
    return random.choice(THEMES)
