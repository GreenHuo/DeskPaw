"""Local decisions for idle gestures, ambient dialogue and click responses."""

from __future__ import annotations

import random
from typing import NamedTuple

from deskpaw.core.bond import Bond


class Utterance(NamedTuple):
    """The pet's opening gesture and line, plus a follow-up if the user pets it."""

    state: str
    text: str
    reply: str = ""


# Keep the opening paw, smile, hop and glance familiar. Later pats tell a little story.
CLICK_REACTIONS = (
    ("paw", "哇，抓到你的手指啦！"),
    ("happy", "汪呜！再来玩一次！"),
    ("bounce", "咻——小短腿起飞！"),
    ("look", "又来逗我？我要咬鞋带咯。"),
    ("paw", "来玩！这次换我戳你。"),
    ("shy", "耳朵尖也算痒痒肉！"),
    ("surprised", "汪！别戳我屁股！"),
    ("proud", "今天的捣蛋冠军就是我！"),
    ("wiggle", "你看，屁股摇成小马达啦！"),
    ("doze", "Zzz……别偷偷戳我屁股哦。"),
)
HEAD_PATS = (
    ("nuzzle", "蹭蹭～等下还想去扒桌子。"),
    ("cuddle", "唔，摸头可以，等下我要拆纸巾！"),
    ("wiggle", "舒服！可是小短腿闲不住！"),
    ("shy", "偷偷啃一下你的手手，轻轻的！"),
    ("listen", "好啦，我要去别处捣乱咯。"),
)
SCENE_LINES = {
    "roam": (
        "这里闻闻！那里嗅嗅！",
        "有没有好吃的？藏哪儿啦？",
        "哒哒哒！小短腿巡逻桌面！",
        "发现新大陆！",
        "去哪里！",
    ),
    "chew_slipper": (
        "拖鞋归我保管啦！",
        "啃一口！",
        "我才不是捣蛋鬼！",
        "鞋子怎么自己跑我嘴里啦？",
    ),
    "chew_cable": ("咦，这根线还挺有弹性！", "我就叼一下下。", "这个鼠标，好像也能叼走！"),
    "rummage": (
        "纸张沙沙的，好好啃！",
        "谁把宝藏藏这里啦？",
        "嘿嘿，悄悄翻一翻。",
        "你的笔笔归我保管啦！",
    ),
    "sneak_snack": ("嘘……就偷吃一块！", "饼干少了一块？我不知道呀。", "咔嚓！你没听见吧？"),
    "solo_ball": ("来玩！", "看我用小短腿颠球！", "球球，别跑！", "左爪接住，右爪拍！"),
    "zoomies": ("咻——小短腿冲刺！", "哒哒哒！", "跑不动啦……才怪！我还能跑！", "汪！追得上我吗？"),
    "yawn": (
        "跑累啦，瘫成一块小狗饼。",
        "歇一小下！等下继续捣乱！",
        "耳朵耷拉下来，不想动咯。",
        "Zzz……别偷偷戳我屁股哦。",
    ),
    "annoyed": ("哼！不理你三秒！", "刚玩到一半呢！", "哼，屁股对着你！"),
}

CAUGHT_LINES = {
    "chew_slipper": "哼，拖鞋还没啃完呢！",
    "chew_cable": "哼！还没拔河就被发现啦！",
    "rummage": "哼！差一点就翻到宝藏了！",
    "sneak_snack": "哼！就差最后一口了！",
}

MISSED_YOU = (
    Utterance("sigh", "喂！怎么不理我，我要哼哼了。", "好吧，原谅你三秒。"),
    Utterance("listen", "汪？你看不见我吗？我在这！", "这回抓到你啦！"),
    Utterance("worried", "再不陪我，我就啃数据线啦。", "那我还是蹭蹭你的手吧！"),
    Utterance("nuzzle", "独自转圈圈，等你理我。", "等到你啦，屁股摇摇！"),
    Utterance("sigh", "呜……无聊到啃自己爪子。", "你的手比我的爪子暖和。"),
)
ENCOURAGEMENT = (
    Utterance("listen", "加油！做完陪我玩！", "好，击个掌再继续！"),
    Utterance("proud", "乖乖干活，我不拆家，暂时！", "说到做到，拖鞋先放下。"),
    Utterance("wiggle", "快点结束，带我去散步！", "我去门口等你！"),
    Utterance("doze", "我安安静静趴着，不吵你。", "摸摸收到啦，你继续忙。"),
)
GENTLE_REACTIONS = {
    "wiggle": ("cuddle", "再摸一下，就一下。"),
    "bounce": ("worried", "咦，你的手有点凉？"),
    "surprised": ("nuzzle", "把小脑袋借你靠靠。"),
    "proud": ("shy", "刚刚偷偷摇了一下尾巴。"),
}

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

MOOD_DIALOGUES = {
    "sad": (
        Utterance("sigh", "今天有点没精神。", "有你摸摸就好些了。"),
        Utterance("sigh", "可以陪我坐一会儿吗？", "靠近一点，暖和。"),
        Utterance("sigh", "尾巴今天不太想动。", "咦，尾巴尖动了一下。"),
        Utterance("sigh", "坏心情躲进毛里了。", "被你揉掉一小团啦。"),
        Utterance("sigh", "今天想当一颗小土豆。", "一颗被摸热了的小土豆。"),
    ),
    "quiet": (
        Utterance("nuzzle", "今天想安静地陪着你。", "我就在这里，汪。"),
        Utterance("nuzzle", "摸摸我会舒服一点。", "谢谢你陪我。"),
        Utterance("shy", "能借一小块地方靠靠吗？", "刚好放得下我的下巴。"),
        Utterance("worried", "我刚才汪得太大声了吗？", "那我小声一点，汪。"),
        Utterance("doze", "说好只眯一只眼……", "另一只也差点睡着了。"),
        Utterance("shy", "有句话藏在耳朵后面。", "小小声说，喜欢你。"),
    ),
    "normal": (
        Utterance("listen", "你今天心情怎么样？", "我陪着你，汪！"),
        Utterance("listen", "忙完了要不要玩球？", "右键丢球，我去捡！"),
        Utterance("doze", "我刚才梦到零食了。", "闻起来可香啦！"),
        Utterance("listen", "要不要休息一下？", "伸伸懒腰，摸摸我。"),
        Utterance("shy", "猜猜我在想什么？", "当然是和你一起玩！"),
        Utterance("worried", "盯着屏幕，眼睛累吗？", "来，跟我一起眨眨眼。"),
        Utterance("surprised", "刚才有颗星星掉下来了！", "嘘，许个愿再放它走。"),
        Utterance("listen", "你听过小狗说悄悄话吗？", "把耳朵凑过来……汪。"),
        Utterance("proud", "我发明了一个新坐姿。", "就是坐着也能等摸摸！"),
    ),
    "happy": (
        Utterance("wiggle", "想听我哼首歌吗？", "汪呜，汪汪呜～"),
        Utterance("wiggle", "今天也想和你一起玩！", "我去找球！"),
        Utterance("proud", "刚才那一趟跑得快吧？", "四条小短腿都出力了！"),
        Utterance("shy", "我的耳朵是不是红了？", "被你一摸，更红啦。"),
        Utterance("surprised", "有蝴蝶停在鼻尖上了！", "阿嚏！它飞走了。"),
        Utterance("cuddle", "这里少了点什么……", "对啦，少了你的摸摸。"),
        Utterance("proud", "今天的值班小狗是谁？", "是我！奖励刚刚收到。"),
    ),
    "cheerful": (
        Utterance("skip", "见到你我就想摇尾巴！", "再玩一会儿吧！"),
        Utterance("skip", "今天超想和你玩球！", "我已经准备好去捡啦！"),
        Utterance("wiggle", "和你待在一起真开心！", "汪！我们是好朋友。"),
        Utterance("surprised", "我的耳朵收到一个信号！", "滴，摸摸已送达。"),
        Utterance("proud", "谁是今天的接球冠军？", "奖杯就用你的手心吧！"),
        Utterance("skip", "数到三就起飞！一、二……", "三！落在你手心里啦。"),
        Utterance("cuddle", "快乐太多，装不下了！", "分你一半，再多一点！"),
    ),
}
CLOSE_DIALOGUES = (
    ("你一来我就认出你啦！", "最喜欢和你待在一起。"),
    ("我们已经是老朋友了！", "再陪我一会儿，汪。"),
    ("还记得我们的暗号吗？", "摸摸头，碰爪爪！"),
    ("你知道我最喜欢哪儿吗？", "就在你手心底下呀。"),
    ("今天的抱抱还没领呢。", "领到啦，先存进毛毛里。"),
)
HUNGRY_DIALOGUES = (
    Utterance(*HUNGRY_REACTION, "摸摸也很暖和，谢谢你。"),
    Utterance("sniff", "谁在敲小鼓？", "原来是我的肚子呀。"),
    Utterance("sniff", "鼻子在找饭碗啦。", "找到你的手了，饭碗呢？"),
)
FULL_DIALOGUES = (
    Utterance("satisfied", "小肚子变成小西瓜了。", "轻轻摸，刚吃饱呢。"),
    Utterance("satisfied", "饭后最适合做什么？", "当然是晒着太阳挨摸啦。"),
    Utterance("doze", "吃饱了，眼皮有点沉。", "再陪你坐一小会儿。"),
)
HANDSHAKE_OFFERS = (
    Utterance("handshake_offer", "要不要握个爪？点我呀！"),
    Utterance("handshake_offer", "伸爪！等你来击掌。"),
    Utterance("handshake_offer", "小爪子准备好啦，碰一下？"),
)
PLAY_OFFERS = (
    Utterance("play", "我想玩球了！右键选丢球～"),
    Utterance("play", "要不要试试接飞盘？"),
    Utterance("play", "你藏零食，我用鼻子找！"),
)

IDLE_ACTIONS = ("idle_blink", "idle_glance", "idle_scratch")
IDLE_FEELINGS = {
    "sad": ("worried", "doze"),
    "quiet": ("shy", "worried"),
    "normal": ("shy", "doze", "surprised"),
    "happy": ("shy", "proud", "surprised"),
    "cheerful": ("proud", "surprised"),
}
CLOSE_AT = 30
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
CHAT_GESTURES = {
    "curious": "listen",
    "happy": "wiggle",
    "excited": "skip",
    "sleepy": "doze",
    "shy": "shy",
    "proud": "proud",
    "surprised": "surprised",
    "worried": "worried",
    "affectionate": "cuddle",
    "sad": "sigh",
}
CHAT_MARKS = {
    "happy": "heart",
    "curious": "question",
    "excited": "heart",
    "sleepy": "snot",
    "shy": "blush",
    "proud": "crown",
    "surprised": "exclaim",
    "worried": "sweat",
    "affectionate": "heart",
    "sad": "tear",
}


def ambient_response(
    bond: Bond, *, hunger_due: bool, previous: str = "", waiting: bool = False, rng=random
) -> Utterance:
    """Give each invitation and conversation a different opening from the last one."""
    if hunger_due:
        options = HUNGRY_DIALOGUES
    elif waiting:
        options = MISSED_YOU
    else:
        chance = rng.random()
        level = bond.level
        talk_limit, handshake_limit = AMBIENT_CHANCES[level]
        if chance < talk_limit:
            options = MOOD_DIALOGUES[level]
            if level not in {"sad", "quiet"}:
                options += ENCOURAGEMENT
            if bond.full:
                options += FULL_DIALOGUES
            if bond.intimacy >= CLOSE_AT:
                options += tuple(
                    Utterance("cuddle", line, reply) for line, reply in CLOSE_DIALOGUES
                )
        elif chance < handshake_limit:
            options = HANDSHAKE_OFFERS
        else:
            options = PLAY_OFFERS
    return rng.choice(tuple(line for line in options if line.text != previous))


def idle_gesture(bond: Bond, previous: str, rng=random, *, play: tuple[str, ...] = ()) -> str:
    level = bond.level
    actions = (*IDLE_ACTIONS, *IDLE_FEELINGS[level], *play, MOOD_REACTIONS[level][0])
    if bond.intimacy >= CLOSE_AT:
        actions += ("cuddle",)
    if bond.hungry:
        actions += (HUNGRY_REACTION[0],)
    elif bond.full:
        actions += (FULL_REACTION[0],)
    return rng.choice(tuple(action for action in actions if action != previous))


def click_reaction(
    level: str, index: int, *, intimacy: int = 0, head: bool = False
) -> tuple[str, str]:
    options = HEAD_PATS if head else CLICK_REACTIONS
    reaction = options[index % len(options)]
    state = reaction[0]
    if state == "happy" and level != "normal":
        return MOOD_REACTIONS[level]
    if level in {"sad", "quiet"} and state in GENTLE_REACTIONS:
        return GENTLE_REACTIONS[state]
    if state == "look" and intimacy >= CLOSE_AT:
        return "cuddle", "一摸就知道是你！"
    return reaction


def chat_pose(current: str, action: str = "none", emotion: str = "neutral") -> str:
    """A conversational response alone must not wake or dislodge the pet."""
    if current in {"perch", "lie", "sleep"}:
        return current
    return CHAT_GESTURES.get(emotion, "happy" if action == "happy" else "look")
