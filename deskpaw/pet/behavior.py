"""Local decisions for idle gestures, ambient dialogue and click responses."""

from __future__ import annotations

import random
from typing import NamedTuple

from deskpaw.core.bond import Bond

CLICK_REACTIONS = (
    ("paw", "握个爪！"),
    ("happy", "嘿嘿，见到你真开心！"),
    ("bounce", "汪！接住我的小跳跃。"),
    ("look", "我在认真看着你哦。"),
)
AMBIENT_DIALOGUES = (
    ("你今天心情怎么样？", "我陪着你，汪！"),
    ("忙完了要不要玩球？", "右键丢球，我去捡！"),
    ("我刚才梦到零食了。", "闻起来可香啦！"),
    ("要不要休息一下？", "伸伸懒腰，摸摸我。"),
    ("猜猜我在想什么？", "当然是和你一起玩！"),
)
MOOD_DIALOGUES = {
    "sad": (
        ("今天有点没精神。", "有你摸摸就好些了。"),
        ("可以陪我坐一会儿吗？", "靠近一点，暖和。"),
    ),
    "happy": (
        ("想听我哼首歌吗？", "汪呜，汪汪呜～"),
        ("今天也想和你一起玩！", "我去找球！"),
    ),
    "quiet": (
        ("今天想安静地陪着你。", "我就在这里，汪。"),
        ("摸摸我会舒服一点。", "谢谢你陪我。"),
    ),
    "cheerful": (
        ("见到你我就想摇尾巴！", "再玩一会儿吧！"),
        ("今天超想和你玩球！", "我已经准备好去捡啦！"),
        ("和你待在一起真开心！", "汪！我们是好朋友。"),
    ),
}
CLOSE_DIALOGUES = (
    ("你一来我就认出你啦！", "最喜欢和你待在一起。"),
    ("我们已经是老朋友了！", "再陪我一会儿，汪。"),
)
# A deliberate check-in and spontaneous idle gestures share the same vocabulary.
MOOD_REACTIONS = {
    "sad": ("sigh", "想安静一会儿，陪陪我吧。"),
    "quiet": ("nuzzle", "想靠着你，摸摸我好吗？"),
    "normal": ("listen", "嗯？我在听呢。"),
    "happy": ("wiggle", "今天开心得摇起来啦！"),
    "cheerful": ("skip", "太开心啦！再跳一下！"),
}
HUNGRY_REACTION = ("sniff", "肚子咕咕叫，想吃饭啦。")
FULL_REACTION = ("satisfied", "吃饱啦，留着下次吧！")

IDLE_ACTIONS = ("idle_blink", "idle_glance", "idle_scratch")
HUNGER_COOLDOWN = 15 * 60
REPLY_WINDOW = 8
# Cumulative probabilities of speaking and offering a paw. The rest is an invitation to play.
AMBIENT_CHANCES = {
    "sad": (0.95, 1.0),
    "quiet": (0.88, 0.97),
    "normal": (0.7, 0.9),
    "happy": (0.6, 0.85),
    "cheerful": (0.55, 0.8),
}
CHAT_GESTURES = {"curious": "listen", "happy": "wiggle", "excited": "skip"}
CHAT_MARKS = {"happy": "heart", "curious": "question", "excited": "heart", "sleepy": "snot"}


class Utterance(NamedTuple):
    state: str
    text: str
    reply: str = ""


def ambient_response(bond: Bond, *, hunger_due: bool, rng=random) -> Utterance:
    if hunger_due:
        return Utterance(*HUNGRY_REACTION, "摸摸也很暖和，谢谢你。")
    chance = rng.random()
    level = bond.level
    talk_limit, handshake_limit = AMBIENT_CHANCES[level]
    if chance < talk_limit:
        dialogues = MOOD_DIALOGUES.get(level, AMBIENT_DIALOGUES)
        if bond.intimacy >= 30:
            dialogues += CLOSE_DIALOGUES
        line, reply = rng.choice(dialogues)
        return Utterance(MOOD_REACTIONS[level][0], line, reply)
    if chance < handshake_limit:
        return Utterance("handshake_offer", "要不要握个爪？点我呀！")
    return Utterance("play", "我想玩球了！右键选丢球～")


def idle_gesture(bond: Bond, previous: str, rng=random) -> str:
    actions = (*IDLE_ACTIONS, MOOD_REACTIONS[bond.level][0])
    if bond.hungry:
        actions += (HUNGRY_REACTION[0],)
    elif bond.full:
        actions += (FULL_REACTION[0],)
    return rng.choice(tuple(action for action in actions if action != previous))


def click_reaction(level: str, index: int) -> tuple[str, str]:
    reaction = CLICK_REACTIONS[index % len(CLICK_REACTIONS)]
    if reaction[0] == "happy" and level != "normal":
        return MOOD_REACTIONS[level]
    return reaction


def chat_pose(current: str, action: str = "none", emotion: str = "neutral") -> str:
    """A conversational response alone must not wake or dislodge the pet."""
    if current in {"perch", "lie", "sleep"}:
        return current
    return CHAT_GESTURES.get(emotion, "happy" if action == "happy" else "look")
