import asyncio
import re

from nonebot import on_command, on_message
from nonebot.adapters.onebot.v11 import Bot, GroupMessageEvent, Message
from nonebot.rule import to_me

from adventure.soup_game import soup_manager, generate_puzzle, answer_question
from adventure.config import config


REVEAL_KEYWORDS = ["揭晓", "揭晓答案", "公布答案", "揭示答案", "投降", "放弃"]


soup_cmd = on_command("soup", priority=5)
soup_question = on_message(rule=to_me(), priority=6, block=False)


def _progress_msg(session) -> str:
    total = len(session.key_elements)
    revealed = len(session.revealed_elements)
    q_left = session.questions_remaining
    t_left = session.time_remaining
    mins = t_left // 60
    secs = t_left % 60
    bar_w = 16
    filled = int(revealed / total * bar_w) if total > 0 else 0
    bar = "#" * filled + "-" * (bar_w - filled)
    pct = int(revealed / total * 100) if total > 0 else 0
    return f"[{bar}] {pct}%  | 剩余 {q_left} 问  {mins}:{secs:02d}"


async def _reveal_solution(bot: Bot, group_id: int, session, reason: str):
    """发送汤底并结束游戏"""
    mvp = session.get_mvp()
    session.status = "finished"

    msg = f"{reason}\n\n汤底：{session.solution}\n\n"
    msg += "\n".join(f"{i+1}. {e}" for i, e in enumerate(session.key_elements))

    if mvp:
        msg += f"\n\n本局 MVP：{mvp[0]}（揭露 {mvp[1]} 个关键要素）"

    await bot.call_api("send_group_msg", group_id=group_id, message=Message(msg))
    soup_manager.remove_session(group_id)


async def _soup_timeout(bot: Bot, group_id: int):
    """30 分钟超时检查"""
    await asyncio.sleep(1800)
    session = soup_manager.get_session(group_id)
    if not session or session.status != "active":
        return
    await _reveal_solution(bot, group_id, session, "时间到了！真遗憾，没有人猜出真相……")


# ── /soup ────────────────────────────────────────

@soup_cmd.handle()
async def handle_soup(bot: Bot, event: GroupMessageEvent):
    group_id = event.group_id

    if soup_manager.has_active(group_id):
        await bot.send(event, "本群已有进行中的海龟汤游戏。")
        return

    await bot.send(event, "正在生成海龟汤谜题，请稍候……")
    await asyncio.sleep(0.5)

    try:
        surface, solution, key_elements = await generate_puzzle()
    except Exception as e:
        await bot.send(event, f"谜题生成失败了：{str(e)[:100]}")
        return

    session = soup_manager.create_session(group_id, surface, solution, key_elements)

    await bot.send(event,
        f"海龟汤游戏开始！\n\n"
        f"汤面：{surface}\n\n"
        f"请在群里 @我 并附上你的问题。\n"
        f"限制：30 个问题 | 30 分钟\n"
        f"发送 @我 揭晓 直接查看答案。"
    )

    # 启动超时检查
    asyncio.create_task(_soup_timeout(bot, group_id))


# ── @Bot 提问 ──────────────────────────────────

@soup_question.handle()
async def handle_soup_question(bot: Bot, event: GroupMessageEvent):
    group_id = event.group_id
    user_id = event.user_id
    nickname = event.sender.card or event.sender.nickname or f"用户{user_id}"
    text = event.get_plaintext().strip()

    session = soup_manager.get_session(group_id)
    if not session or session.status != "active":
        return

    if not text or text.startswith("/"):
        return

    # ── 揭晓 ──
    if any(kw in text for kw in REVEAL_KEYWORDS):
        await _reveal_solution(bot, group_id, session, "汤底揭晓！")
        return

    # ── 超时检查 ──
    if session.is_expired:
        await _reveal_solution(bot, group_id, session, "时间到了！真遗憾，没有人猜出真相……")
        return

    # ── 问题数检查 ──
    if session.questions_remaining <= 0:
        await bot.send(event, "问题已经用完了！")
        return

    # ── 回答问题 ──
    is_last = session.questions_remaining == 1

    try:
        answer, revealed = await answer_question(session, user_id, nickname, text)

        reply_parts = [f"答案：{answer}"]
        if revealed:
            reply_parts.append(f"（揭露 {len(revealed)} 个线索）")

        if is_last:
            reply_parts.append("\n（这是最后一个问题了）")

        reply_parts.append(f"\n{_progress_msg(session)}")
        await bot.send(event, "".join(reply_parts))

        # ── 检查是否达成胜利 / 用完 ──
        if session.is_finished and session.progress >= 0.8:
            await _reveal_solution(bot, group_id, session, "谜底已基本揭开！")
        elif session.questions_remaining <= 0 and not session.is_finished:
            await _reveal_solution(bot, group_id, session, "问题用完了！真遗憾，没能猜出真相……")

    except Exception as e:
        await bot.send(event, f"处理问题出错了：{str(e)[:100]}")
