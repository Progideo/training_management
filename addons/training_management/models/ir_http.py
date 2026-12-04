from odoo import models


class IrHttp(models.AbstractModel):
    _inherit = "ir.http"

    @classmethod
    def _get_translation_frontend_modules_name(cls):
        # Strings of the portal scripts (answering and correcting evaluations, signatures...).
        return super()._get_translation_frontend_modules_name() + ["training_management"]
