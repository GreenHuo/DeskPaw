"""MCP draft, list controls and credential boundaries in the settings dialog."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

from deskpaw.config import MCPHTTPServerConfig, MCPServerConfig, Settings
from deskpaw.ui.mcp_dialogs import MCPHTTPServerDialog, MCPServerDialog
from deskpaw.ui.mcp_settings import MCPDraft
from deskpaw.ui.settings import SettingsDialog

URL = "https://example.com/mcp"
NEW_URL = "https://example.com/replacement"


class MCPDraftTests(unittest.TestCase):
    def test_duplicate_checks_span_transports_and_leave_rejected_edits_untouched(self):
        draft = MCPDraft(Settings())
        draft.put(MCPServerConfig("本地", "python"))
        draft.put(MCPHTTPServerConfig("远程", URL), token="first")
        draft.put(MCPHTTPServerConfig("备用", NEW_URL, False))
        for server, row in (
            (MCPServerConfig("远程", "python"), None),
            (MCPServerConfig("备用", "python"), 0),
            (MCPHTTPServerConfig("本地", URL), 0),
            (MCPHTTPServerConfig("新服务", NEW_URL), 0),
            (MCPHTTPServerConfig("新服务", URL), None),
        ):
            with self.subTest(server=server), self.assertRaises(ValueError):
                draft.put(server, row, "rejected")
        self.assertEqual([s.name for s in draft.stdio], ["本地"])
        self.assertEqual([s.name for s in draft.http], ["远程", "备用"])
        self.assertEqual(draft.pending_tokens, {URL: "first"})

    def test_token_changes_follow_final_urls_and_never_move_between_endpoints(self):
        draft = MCPDraft(Settings(mcp_http_servers=[MCPHTTPServerConfig("旧", URL)]))
        draft.put(MCPHTTPServerConfig("旧", URL), 0, "pending")
        draft.put(MCPHTTPServerConfig("改名", URL, False), 0)
        self.assertEqual(draft.pending_tokens, {URL: "pending"})
        draft.put(MCPHTTPServerConfig("改名", NEW_URL), 0)
        self.assertEqual(draft.pending_tokens, {})
        self.assertEqual(draft.removed_urls, {URL})
        draft.put(MCPHTTPServerConfig("改名", NEW_URL), 0, "temporary")
        draft.remove(draft.http[0])
        self.assertEqual(draft.removed_urls, {URL})
        self.assertEqual(draft.pending_tokens, {})
        draft.put(MCPHTTPServerConfig("恢复", URL))
        self.assertEqual(draft.removed_urls, set())
        draft.put(MCPHTTPServerConfig("恢复", URL.replace("example", "EXAMPLE")), 0)
        self.assertEqual(draft.removed_urls, set())


class MCPSettingsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(folder) / "settings.json"
        self.enterContext(patch("deskpaw.config.settings.settings_path", return_value=self.path))
        self.enterContext(patch("deskpaw.ui.settings.os", environ={}))
        self.enterContext(patch("deskpaw.ui.settings.get_api_key", return_value=""))
        self.save_key = self.enterContext(patch("deskpaw.ui.settings.save_api_key"))
        self.save_token = self.enterContext(patch("deskpaw.ui.settings.save_mcp_token"))
        self.delete_token = self.enterContext(patch("deskpaw.ui.settings.delete_mcp_token"))
        self.warning = self.enterContext(patch.object(QMessageBox, "warning"))

    def dialog(self, settings):
        dialog = SettingsDialog(settings, initial_tab="mcp")
        self.addCleanup(dialog.close)
        return dialog

    def test_both_pages_add_edit_and_remove_while_preserving_selection(self):
        dialog = self.dialog(Settings())

        def add(editor):
            editor.name.setText("远程" if isinstance(editor, MCPHTTPServerDialog) else "本地")
            if isinstance(editor, MCPHTTPServerDialog):
                editor.url.setText(URL)
                editor.token_input.setText(" pending ")
            else:
                editor.command.setText("python")
                editor.args.setPlainText('["-m", "docs"]')
            editor._save()
            return editor.result()

        def disable(editor):
            editor.enabled.setChecked(False)
            editor._save()
            return editor.result()

        for page, editor, endpoint in (
            (dialog.mcp_page, MCPServerDialog, "python"),
            (dialog.http_mcp_page, MCPHTTPServerDialog, URL),
        ):
            with self.subTest(endpoint=endpoint):
                self.assertFalse(page.edit_button.isEnabled())
                self.assertFalse(page.remove_button.isEnabled())
                with patch.object(editor, "exec", add):
                    page.add_button.click()
                self.assertEqual(page.server_list.currentRow(), 0)
                self.assertTrue(page.edit_button.isEnabled())
                with patch.object(editor, "exec", disable):
                    page.edit_button.click()
                self.assertIn(f"已停用 · {endpoint}", page.server_list.item(0).text())
        self.assertEqual(dialog.mcp_servers[0].args, ["-m", "docs"])
        self.assertEqual(dialog._pending_http_tokens, {URL: "pending"})
        for page in (dialog.mcp_page, dialog.http_mcp_page):
            page.remove_button.click()
            self.assertEqual(page.server_list.currentRow(), -1)
            self.assertFalse(page.remove_button.isEnabled())
        self.assertEqual(dialog._pending_http_tokens, {})
        self.save_token.assert_not_called()
        self.delete_token.assert_not_called()
        self.warning.assert_not_called()

    def test_limit_is_per_transport_and_cancel_discards_all_edits(self):
        original = Settings(
            mcp_servers=[MCPServerConfig(str(i), "python", ["-m"]) for i in range(12)],
            mcp_http_servers=[MCPHTTPServerConfig("远程", URL)],
        )
        dialog = self.dialog(original)
        self.assertFalse(dialog.mcp_page.add_button.isEnabled())
        self.assertTrue(dialog.http_mcp_page.add_button.isEnabled())
        dialog.mcp_servers[0].args.append("draft")
        dialog.mcp_list.setCurrentRow(11)
        dialog.mcp_page.remove_button.click()
        self.assertEqual(dialog.mcp_list.currentRow(), 10)
        self.assertTrue(dialog.mcp_page.add_button.isEnabled())
        dialog.http_mcp_page.remove_button.click()
        dialog.reject()
        self.assertEqual(original.mcp_servers[0].args, ["-m"])
        self.assertEqual(len(original.mcp_servers), 12)
        self.assertEqual(original.mcp_http_servers[0].url, URL)
        self.delete_token.assert_not_called()
        self.assertFalse(self.path.exists())

    def test_invalid_lists_are_rejected_before_any_credential_write(self):
        dialog = self.dialog(Settings(mcp_servers=[MCPServerConfig("同名", "python")]))
        dialog.http_mcp_servers.append(MCPHTTPServerConfig("同名", URL))
        dialog._pending_http_tokens[URL] = "pending"
        dialog.key.setText("fake-key")
        dialog._save()
        self.warning.assert_called_once()
        self.save_key.assert_not_called()
        self.save_token.assert_not_called()
        self.assertFalse(self.path.exists())

    def test_saved_endpoint_cleanup_waits_for_settings_write_and_retry(self):
        original = Settings(mcp_http_servers=[MCPHTTPServerConfig("旧", URL)])
        dialog = self.dialog(original)
        dialog.mcp.put(MCPHTTPServerConfig("新", NEW_URL), 0)
        with patch.object(Settings, "save", side_effect=OSError("不可写")):
            dialog._save()
        self.assertIs(dialog.settings, original)
        self.delete_token.assert_not_called()
        self.warning.assert_called_once()
        dialog.mcp.put(MCPHTTPServerConfig("新", NEW_URL), 0, "new-token")
        dialog._save()
        self.assertEqual(dialog.result(), QDialog.DialogCode.Accepted)
        self.assertEqual(Settings.load(self.path).mcp_http_servers[0].url, NEW_URL)
        self.assertNotIn("new-token", self.path.read_text(encoding="utf-8"))
        self.save_token.assert_called_once_with(NEW_URL, "new-token")
        self.delete_token.assert_called_once_with(URL)
