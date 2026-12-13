"""#85: messages raised by Python code are read from the .po files only when marked as such."""

from odoo.modules.module import get_module_path
from odoo.tests import TransactionCase, tagged
from odoo.tools.translate import code_translations

MODULES = ("training_management", "training_management_sale", "training_management_interactive")


@tagged("post_install", "-at_install")
class TestCodeTranslations(TransactionCase):
    def test_python_messages_are_flagged_for_runtime_translation(self):
        for module in MODULES:
            path = get_module_path(module)
            if not path:
                continue
            with open(f"{path}/i18n/fr.po", encoding="utf-8") as stream:
                blocks = stream.read().split("\n\n")
            for block in blocks:
                lines = block.split("\n")
                python = any(line.startswith("#: code:") and ".py:" in line for line in lines)
                with self.subTest(module=module, entry=next((text for text in lines if text.startswith("msgid")), "")):
                    self.assertFalse(python and "#. odoo-python" not in lines)

    def test_session_change_title_is_french(self):
        translations = code_translations.get_python_translations("training_management", "fr_FR")
        self.assertEqual(translations.get("Change Session"), "Modifier la séance")
