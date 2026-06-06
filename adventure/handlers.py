import asyncio

from nonebot import on_command, on_message
from nonebot.adapters.onebot.v11 import Bot, GroupMessageEvent, Message
from nonebot.rule import Rule

from adventure.game_state import game_manager
from adventure.models import AdventureStatus, Player, RoundInfo
from adventure.story_generator import generate_story_start, generate_story_continue
from adventure.themes import get_random_theme
from adventure.config import config


# ── helpers ───────────────────────────────────────

def _is_choice_msg(event: GroupMessageEvent) -> bool:
    return event.get_plaintext().strip() in ("1", "2", "3", "4")

choice_rule = Rule(_is_choice_msg)


def _nickname(event: GroupMessageEvent) -> str:
    return event.sender.card or event.sender.nickname or f"用户{event.user_id}"


# ── matchers ──────────────────────────────────────

adventure_cmd = on_command("冒险", priority=5)
join_cmd = on_command("加入", priority=5)
quit_cmd = on_command("退队", priority=5)
status_cmd = on_command("状态", priority=5)
choice_msg = on_message(rule=choice_rule, priority=5)


# ── /冒险 ────────────────────────────────────────

@adventure_cmd.handle()
async def handle_adventure(bot: Bot, event: GroupMessageEvent):
    group_id = event.group_id
    user_id = event.user_id
    name = _nickname(event)

    session = game_manager.get_session(group_id)
    if session and session.status in (AdventureStatus.SIGNUP, AdventureStatus.ACTIVE):
        await bot.send(event, "本群已有进行中的冒险，结束当前冒险后才能开新局。")
        return

    theme = get_random_theme()
    session = game_manager.create_session(group_id)
    session.theme = theme
    session.players.append(Player(user_id=user_id, nickname=name, joined_order=1))

    await bot.send(event,
        f"新的冒险即将开始！\n"
        f"主题：{theme}\n"
        f"需要 1~4 位冒险者，回复「/加入」报名参与！\n"
        f"{config.signup_timeout} 秒后截止，人数不足将自动取消。"
    )

    asyncio.create_task(_signup_timeout(bot, group_id))


# ── /加入 ────────────────────────────────────────

@join_cmd.handle()
async def handle_join(bot: Bot, event: GroupMessageEvent):
    group_id = event.group_id
    user_id = event.user_id
    name = _nickname(event)

    session = game_manager.get_session(group_id)
    if not session or session.status != AdventureStatus.SIGNUP:
        await bot.send(event, "当前没有在报名的冒险。发送「/冒险」创建新冒险吧！")
        return

    if any(p.user_id == user_id for p in session.players):
        await bot.send(event, "你已经加入冒险了！")
        return

    if len(session.players) >= 4:
        await bot.send(event, "队伍已满（最多4人），无法再加入。")
        return

    session.players.append(
        Player(user_id=user_id, nickname=name, joined_order=len(session.players) + 1)
    )

    count = len(session.players)
    if count >= 4:
        await bot.send(event, f"{name} 加入了冒险！（{count}/4）\n队伍已满，冒险即将开始！")
        await _start_adventure(bot, group_id)
    else:
        await bot.send(event, f"{name} 加入了冒险！（{count}/4）")


# ── /退队 ────────────────────────────────────────

@quit_cmd.handle()
async def handle_quit(bot: Bot, event: GroupMessageEvent):
    group_id = event.group_id
    user_id = event.user_id

    session = game_manager.get_session(group_id)
    if not session:
        await bot.send(event, "当前没有进行中的冒险。")
        return

    if not session.remove_player(user_id):
        await bot.send(event, "你不在冒险队伍中。")
        return

    if len(session.players) < 1:
        was_signup = session.status == AdventureStatus.SIGNUP
        game_manager.remove_session(group_id)
        msg = "队伍已空，冒险已取消。" if was_signup else "冒险因无人而终止。"
        await bot.send(event, msg)
    else:
        await bot.send(event, f"已退出冒险。剩余 {len(session.players)} 人。")


# ── /状态 ────────────────────────────────────────

@status_cmd.handle()
async def handle_status(bot: Bot, event: GroupMessageEvent):
    group_id = event.group_id
    session = game_manager.get_session(group_id)
    if not session:
        await bot.send(event, "当前群没有进行中的冒险。发送「/冒险」开始一局吧！")
        return

    lines = []
    for i, p in enumerate(session.players):
        role = f"（{p.role_name}）" if p.role_name else ""
        lines.append(f"  {i + 1}. {p.nickname}{role}")

    leader = session.current_leader
    leader_name = leader.nickname if leader else "无"

    status_label = {
        AdventureStatus.SIGNUP: "报名中",
        AdventureStatus.ACTIVE: "冒险进行中",
        AdventureStatus.FINISHED: "已结束",
        AdventureStatus.CANCELLED: "已取消",
    }.get(session.status, "未知")

    await bot.send(event,
        f"冒险状态\n"
        f"状态：{status_label}\n"
        f"主题：{session.theme}\n"
        f"回合：第 {session.current_round} 轮\n"
        f"当前队长：{leader_name}\n"
        f"队员（{len(session.players)}人）：\n" + "\n".join(lines)
    )


# ── 队长选数字 ──────────────────────────────────

@choice_msg.handle()
async def handle_choice(bot: Bot, event: GroupMessageEvent):
    group_id = event.group_id
    user_id = event.user_id
    choice_str = event.get_plaintext().strip()
    choice_num = int(choice_str)

    session = game_manager.get_session(group_id)
    if not session or session.status != AdventureStatus.ACTIVE:
        return

    leader = session.current_leader
    if not leader or leader.user_id != user_id:
        return

    if not session.rounds:
        return

    current_round = session.rounds[-1]
    if current_round.chosen_option != 0:
        return

    if choice_num < 1 or choice_num > len(current_round.choices):
        await bot.send(event, f"请输入 1~{len(current_round.choices)} 之间的数字。")
        return

    chosen_text = current_round.choices[choice_num - 1]
    current_round.chosen_option = choice_num

    await bot.send(event,
        f"队长 {leader.nickname} 选择了：选项{choice_num} - {chosen_text}\n"
        f"故事正在展开……"
    )

    try:
        story, choices, is_finished, messages = await generate_story_continue(
            session.message_history,
            leader.nickname,
            choice_num,
            chosen_text,
        )
        session.message_history = messages

        if is_finished:
            await bot.send(event,
                f"{story}\n\n冒险结束！感谢各位冒险者的参与！"
            )
            game_manager.remove_session(group_id)
            return

        session.advance_to_next_leader()
        next_leader = session.current_leader

        new_round = RoundInfo(
            round_number=session.current_round,
            leader_id=next_leader.user_id,
            story_text=story,
            choices=choices,
        )
        session.rounds.append(new_round)

        choice_lines = "\n".join(f"{i + 1}. {c}" for i, c in enumerate(choices))
        await bot.send(event,
            f"{story}\n\n"
            f"━━━ 请选择 ━━━\n"
            f"{choice_lines}\n\n"
            f"当前队长：{next_leader.nickname}，请回复数字做出选择。"
        )

    except Exception as e:
        await bot.send(event, f"故事生成出错了：{str(e)[:100]}\n请让队长重新选择。")


# ── 内部流程 ──────────────────────────────────────

async def _signup_timeout(bot: Bot, group_id: int):
    """报名超时后检查人数"""
    await asyncio.sleep(config.signup_timeout)
    session = game_manager.get_session(group_id)
    if not session or session.status != AdventureStatus.SIGNUP:
        return

    if len(session.players) < 1:
        game_manager.remove_session(group_id)
        await bot.call_api(
            "send_group_msg",
            group_id=group_id,
            message=Message("报名人数不足，冒险已取消。"),
        )
    else:
        await _start_adventure(bot, group_id)


async def _start_adventure(bot: Bot, group_id: int):
    """开始冒险：生成开场故事并发送"""
    session = game_manager.get_session(group_id)
    if not session:
        return

    session.status = AdventureStatus.ACTIVE
    session.current_round = 1

    await bot.call_api(
        "send_group_msg",
        group_id=group_id,
        message=Message(
            f"冒险开始！\n"
            f"主题：{session.theme}\n"
            f"队长顺序：{' → '.join(p.nickname for p in session.players)}"
        ),
    )

    try:
        story, choices, history = await generate_story_start(
            session.theme, session.players
        )
        session.message_history = history

        first_leader = session.current_leader
        first_round = RoundInfo(
            round_number=1,
            leader_id=first_leader.user_id,
            story_text=story,
            choices=choices,
        )
        session.rounds.append(first_round)

        choice_lines = "\n".join(f"{i + 1}. {c}" for i, c in enumerate(choices))
        await bot.call_api(
            "send_group_msg",
            group_id=group_id,
            message=Message(
                f"{story}\n\n"
                f"━━━ 请选择 ━━━\n"
                f"{choice_lines}\n\n"
                f"当前队长：{first_leader.nickname}，请回复数字做出选择。"
            ),
        )
    except Exception as e:
        await bot.call_api(
            "send_group_msg",
            group_id=group_id,
            message=Message(f"开局故事生成失败了：{str(e)[:100]}"),
        )
        game_manager.remove_session(group_id)

