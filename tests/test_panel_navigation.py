"""Exercise the management panel through its visible controls."""

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from deskpaw.config import Settings
from deskpaw.pet.constants import IDLE_PLAY
from deskpaw.pet.window import PetWindow
from deskpaw.ui.controls import DesktopControls

TABS = ("日常", "自己玩", "小游戏", "魔法", "桌面")


class PanelNavigationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.pet = PetWindow(Settings(roam=False))
        self.addCleanup(self.pet.close)
        self.addCleanup(self.pet.shutdown)
        self.pet.show()
        self.pet.tick_timer.stop()
        controls = self.pet.desktop_controls = DesktopControls(self.pet)
        self.panel = controls.panel
        self.addCleanup(self.panel.close)
        controls.show_panel()
        self.app.processEvents()

    def switch(self, name):
        tabs = self.panel.tabs
        index = TABS.index(name)
        target = tabs.tabRect(index).center()
        self.assertTrue(tabs.rect().contains(target))
        QTest.mouseClick(tabs, Qt.MouseButton.LeftButton, pos=target)
        self.app.processEvents()
        self.assertEqual(self.panel.pages.currentIndex(), index)

    def test_daily_opens_first_and_each_page_shows_only_its_own_actions(self):
        panel = self.panel
        self.assertEqual(tuple(panel.tabs.tabText(i) for i in range(panel.tabs.count())), TABS)
        self.assertEqual(panel.tabs.currentIndex(), 0)
        self.assertTrue(panel.sleep_button.isVisible())
        groups = {
            "日常": (panel.feed_button, panel.sleep_button),
            "自己玩": panel.play_buttons.values(),
            "小游戏": panel.game_buttons,
            "魔法": [button for button, _ in panel.spell_buttons],
            "桌面": (panel.visibility, panel.pause, panel.lock, panel.more),
        }
        opening_size = panel.size()
        for page in TABS:
            with self.subTest(page=page):
                self.switch(page)
                self.assertEqual(panel.size(), opening_size)
                self.assertTrue(panel.portrait.isVisible())
                for group, buttons in groups.items():
                    for button in buttons:
                        self.assertEqual(button.isVisible(), group == page)

    def test_stop_is_available_on_every_page_during_a_game(self):
        panel = self.panel
        self.switch("小游戏")
        QTest.mouseClick(panel.game_buttons[0], Qt.MouseButton.LeftButton)
        for name in TABS:
            self.switch(name)
            self.assertTrue(panel.stop.isVisible())
        QTest.mouseClick(panel.stop, Qt.MouseButton.LeftButton)
        self.assertEqual(self.pet.game_mode, "off")
        self.assertFalse(panel.stop.isVisible())

    def test_solo_actions_respect_lock_and_pause_and_allow_quick_recovery(self):
        self.switch("自己玩")
        buttons = self.panel.play_buttons
        self.assertEqual(set(buttons), set(IDLE_PLAY))
        for action, button in buttons.items():
            self.assertEqual(button.accessibleName(), IDLE_PLAY[action].label)
            QTest.mouseClick(button, Qt.MouseButton.LeftButton)
            self.assertEqual(self.pet.state, action)
        self.switch("桌面")
        QTest.mouseClick(self.panel.lock, Qt.MouseButton.LeftButton)
        self.switch("自己玩")
        self.assertFalse(buttons["zoomies"].isEnabled())
        self.assertTrue(buttons["solo_ball"].isEnabled())
        self.assertTrue(self.panel.restore_button.isVisible())
        QTest.mouseClick(self.panel.restore_button, Qt.MouseButton.LeftButton)
        self.assertTrue(buttons["zoomies"].isEnabled())
        self.pet.set_paused(True)
        self.assertFalse(any(button.isEnabled() for button in buttons.values()))
        self.assertTrue(self.panel.restore_button.isVisible())
        QTest.mouseClick(self.panel.restore_button, Qt.MouseButton.LeftButton)
        self.assertTrue(all(button.isEnabled() for button in buttons.values()))

    def test_hidden_pet_can_be_recovered_without_a_tray(self):
        self.assertFalse(self.pet.desktop_controls.tray.isVisible())
        self.switch("桌面")
        QTest.mouseClick(self.panel.visibility, Qt.MouseButton.LeftButton)
        self.assertFalse(self.pet.isVisible())
        self.assertTrue(self.panel.restore_button.isVisible())
        QTest.mouseClick(self.panel.restore_button, Qt.MouseButton.LeftButton)
        self.assertTrue(self.pet.isVisible())
        self.pet.hide_pet()
        QTest.keyClick(self.panel, Qt.Key.Key_Escape)
        self.assertFalse(self.panel.isVisible())
        self.assertTrue(self.pet.isVisible())
