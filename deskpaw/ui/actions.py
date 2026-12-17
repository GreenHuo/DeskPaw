"""Shared commands for the pet, tray menus and management panel."""

from __future__ import annotations

from collections.abc import Callable
from functools import partial
from typing import TYPE_CHECKING, NamedTuple

from PySide6.QtGui import QActionGroup
from PySide6.QtWidgets import QApplication, QMenu, QWidget

from deskpaw.pet.constants import IDLE_PLAY, SPELLS
from deskpaw.pet.sleep import SLEEP_CHOICES

from .theme import add_action, icon

if TYPE_CHECKING:
    from deskpaw.pet.window import PetWindow

SAVE_WARNING = "养成数据暂未保存，稍后自动重试"


class Command(NamedTuple):
    title: str
    symbol: str
    run: Callable[[], None]
    hint: str = ""


def interactions(pet: PetWindow) -> dict[str, Command]:
    return {
        "chat": Command("聊一聊", "chat", pet.open_chat),
        "mood": Command("看看心情", "happy", pet.show_mood),
        "handshake": Command("握爪", "paw", pet.offer_handshake),
        "feed": Command("喂食", "feed", pet.feed),
        "play": Command("逗它玩", "play", partial(pet.action, "play", "好耶！一起玩！")),
        "sleep": Command("睡觉", "sleep", pet.sleep),
    }


def sleep_menu(parent: QWidget, pet: PetWindow) -> QMenu:
    menu = QMenu("睡姿", parent)
    menu.setIcon(icon("sleep"))
    choices = QActionGroup(menu)
    for pose, title in SLEEP_CHOICES.items():
        action = menu.addAction(title)
        action.setData(pose)
        action.setCheckable(True)
        action.setChecked(pose == pet.sleep_choice)
        choices.addAction(action)
    choices.triggered.connect(lambda action: pet.sleep_in(action.data()))
    return menu


def spells(pet: PetWindow) -> tuple[Command, ...]:
    hints = {
        "levitate": "闭上眼，跟着星轨慢慢飘起来",
        "meteor": "抬头追着流星，悄悄许个愿",
        "bloom": "挥一挥小爪子，让脚边开满花",
    }
    return tuple(
        Command(pose.label, key, partial(pet.cast_spell, key), hints[key])
        for key, pose in SPELLS.items()
    )


def solo_actions(pet: PetWindow) -> dict[str, Command]:
    return {
        key: Command(
            pose.label, "ball" if key == "solo_ball" else "paw", partial(pet.play_alone, key)
        )
        for key, pose in IDLE_PLAY.items()
    }


def solo_block_reason(pet: PetWindow, key: str) -> str:
    if key == "zoomies" and pet.desktop.locked:
        return "请先解锁位置"
    return pet.action_block_reason()


def games(pet: PetWindow) -> tuple[Command, ...]:
    return (
        Command("丢球", "ball", pet.start_fetch_game, "甩手投球，追逐捡回"),
        Command(
            "接飞盘", "frisbee", partial(pet.start_fetch_game, "frisbee"), "空中追赶，跳起接住"
        ),
        Command("追光点", "light", pet.start_light_game, "跟着你的鼠标跑"),
        Command("找零食", "snack", pet.start_snack_game, "猜猜零食藏在哪"),
        Command("五子棋", "gomoku", pet.start_gomoku_game, "你执黑，与柯基对弈"),
    )


def game_title(reason: str) -> str:
    return f"小游戏 · {reason}" if reason else "小游戏"


def populate_menu(menu: QMenu, pet: PetWindow) -> None:
    bond = pet.bond
    status = f"{bond.mood_name} {bond.mood} · 饱食度 {bond.satiety} · 亲密度 {bond.intimacy}"
    add_action(menu, status, "pet").setEnabled(False)
    if bond.save_failed:
        menu.addAction(SAVE_WARNING).setEnabled(False)
    menu.addSeparator()
    commands = interactions(pet)
    chat = commands.pop("chat")
    add_action(menu, chat.title, chat.symbol, chat.run)
    group = menu.addMenu("互动")
    group.setIcon(icon("paw"))
    for command in commands.values():
        add_action(group, command.title, command.symbol, command.run)
    group.addMenu(sleep_menu(group, pet))

    reason = pet.action_block_reason()
    play = group.addMenu("自己玩")
    play.setIcon(icon("play"))
    for key, command in solo_actions(pet).items():
        item = add_action(play, command.title, command.symbol, command.run)
        item.setEnabled(not solo_block_reason(pet, key))

    group = menu.addMenu(f"魔法 · {reason}" if reason else "魔法")
    group.setIcon(icon("levitate", "#7258ba"))
    for command in spells(pet):
        add_action(group, command.title, command.symbol, command.run).setEnabled(not reason)

    reason = pet.game_block_reason()
    group = menu.addMenu(game_title(reason))
    group.setIcon(icon("ball"))
    for command in games(pet):
        add_action(group, command.title, command.symbol, command.run).setEnabled(not reason)
    group.addSeparator()
    add_action(group, "结束游戏", "stop", pet.stop_game).setEnabled(pet.game_mode != "off")

    desktop = menu.addMenu("桌面控制")
    desktop.setIcon(icon("window"))
    add_control_actions(desktop, pet)
    menu.addSeparator()
    if pet.desktop_controls is not None:
        add_action(menu, "宠物管理", "pet", pet.desktop_controls.show_panel)
    add_action(menu, "设置", "settings", pet.open_settings)
    if pet.desktop_controls is not None and pet.desktop_controls.updater is not None:
        updater = pet.desktop_controls.updater
        add_action(menu, updater.menu_title(), "window", updater.show_status)
    add_action(menu, "退出", "quit", QApplication.instance().quit)


def add_control_actions(menu: QMenu, pet: PetWindow) -> None:
    visible = pet.isVisible()
    add_action(
        menu,
        "隐藏宠物" if visible else "显示宠物",
        "hide" if visible else "show",
        pet.toggle_visibility,
    )
    for text, symbol, checked, toggle in (
        ("暂停活动", "pause", pet.desktop.paused, pet.set_paused),
        ("锁定位置", "lock", pet.desktop.locked, pet.set_locked),
    ):
        action = add_action(menu, text, symbol)
        action.setCheckable(True)
        action.setChecked(checked)
        action.triggered.connect(toggle)
    add_placement_actions(menu, pet)


def add_placement_actions(menu: QMenu, pet: PetWindow) -> None:
    windows = menu.addMenu("趴到程序窗口上")
    windows.setIcon(icon("window"))
    windows.setEnabled(not pet.desktop.locked)
    windows.aboutToShow.connect(lambda: _populate_windows(windows, pet))
    add_action(menu, "回到桌面", "home", pet.return_to_desktop).setEnabled(
        pet.can_return_to_desktop()
    )


def _populate_windows(menu: QMenu, pet: PetWindow) -> None:
    menu.clear()
    surfaces = pet.available_perches()
    if not surfaces:
        menu.addAction(pet.window_provider.error or "暂无可停靠的程序窗口").setEnabled(False)
    for surface in surfaces:
        add_action(menu, surface.label.replace("&", "&&"), "window", partial(pet.perch_on, surface))
