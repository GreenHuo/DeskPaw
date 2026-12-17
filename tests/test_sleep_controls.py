import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QMenu, QToolButton

from deskpaw.config import Settings
from deskpaw.pet.sleep import SLEEP_CHOICES
from deskpaw.pet.window import PetWindow
from deskpaw.ui.controls import DesktopControls


class SleepControlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.pet = PetWindow(Settings(roam=False))
        self.addCleanup(self.pet.close)
        self.addCleanup(self.pet.shutdown)
        self.pet.show()
        self.pet.tick_timer.stop()
        self.controls = DesktopControls(self.pet)
        self.pet.desktop_controls = self.controls
        self.panel = self.controls.panel
        self.addCleanup(self.panel.close)

    def test_split_button_selects_poses_and_keeps_one_click_auto_sleep(self):
        button = next(b for b in self.panel.findChildren(QToolButton) if b.text() == "睡觉")
        self.assertEqual(button.popupMode(), QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        items = button.menu().actions()
        self.assertEqual([a.text() for a in items], list(SLEEP_CHOICES.values()))
        button.click()
        self.assertEqual(self.pet.state, "yawn")
        for key, item in zip(SLEEP_CHOICES, items, strict=True):
            with self.subTest(pose=key):
                item.trigger()
                self.assertEqual(self.pet.sleep_choice, key)
                self.assertEqual([a for a in items if a.isChecked()], [item])
        button.click()
        self.assertEqual(self.pet.sleep_choice, "auto")
        self.assertTrue(items[0].isChecked())

    def test_reopening_tray_and_context_menus_reflects_the_last_selection(self):
        for source, pose in (("pet", "curl"), ("tray", "belly"), ("pet", "auto"), ("tray", "flat")):
            if source == "tray":
                menu = self.controls.menu
                menu.aboutToShow.emit()
            else:
                menu = QMenu()
                self.pet.populate_menu(menu)
            interaction = next(a.menu() for a in menu.actions() if a.text() == "互动")
            options = next(a.menu() for a in interaction.actions() if a.text() == "睡姿")
            items = options.actions()
            self.assertEqual([a.text() for a in items], list(SLEEP_CHOICES.values()))
            selected = [a.text() for a in items if a.isChecked()]
            self.assertEqual(selected, [SLEEP_CHOICES[self.pet.sleep_choice]])
            next(a for a in items if a.text() == SLEEP_CHOICES[pose]).trigger()
            self.assertEqual(self.pet.sleep_choice, pose)
            checked = [a.text() for a in self.panel.sleep_menu.actions() if a.isChecked()]
            self.assertEqual(checked, [SLEEP_CHOICES[pose]])
            self.assertEqual(self.panel.state_label.text(), self.pet.state_label)
