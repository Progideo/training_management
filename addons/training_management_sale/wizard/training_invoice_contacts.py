"""Portal contacts of training invoices, also once posted (#90, REQ-42)."""

from odoo import Command, api, fields, models
from odoo.exceptions import UserError


class TrainingInvoiceContacts(models.TransientModel):
    _name = "training.invoice.contacts"
    _description = "Authorize Portal Contacts on Training Invoices"

    invoice_ids = fields.Many2many("account.move", string="Invoices", readonly=True)
    customer_id = fields.Many2one("res.partner", compute="_compute_customer_id")
    partner_ids = fields.Many2many(
        "res.partner",
        string="Contacts to Authorize",
        domain="[('commercial_partner_id', '=', customer_id), ('is_company', '=', False)]",
    )

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        if self.env.context.get("active_model") == "account.move":
            values["invoice_ids"] = [Command.set(self.env.context.get("active_ids") or [])]
        return values

    @api.depends("invoice_ids")
    def _compute_customer_id(self):
        for wizard in self:
            wizard.customer_id = wizard.invoice_ids.commercial_partner_id[:1]

    def action_apply(self):
        self.ensure_one()
        user = self.env.user
        if not (user.has_group("sales_team.group_sale_salesman") or user.has_group("account.group_account_invoice")):
            raise UserError(self.env._("Only sales or invoicing staff may authorize invoice contacts."))
        invoices = self.invoice_ids
        invoices.check_access("read")
        if not invoices or not all(invoices.mapped("training_is_sale_invoice")):
            raise UserError(self.env._("Choose training invoices only."))
        customer = invoices.commercial_partner_id
        if len(customer) != 1 or len(invoices.company_id) != 1:
            raise UserError(self.env._("Choose the invoices of a single customer and company."))
        if not self.partner_ids or any(partner.commercial_partner_id != customer for partner in self.partner_ids):
            raise UserError(self.env._("Choose contacts of the invoiced customer."))
        # Checked above: only the portal grant of these training invoices changes, posted or not.
        invoices.sudo().write({"training_portal_partner_ids": [Command.link(p.id) for p in self.partner_ids]})
        for invoice in invoices.sudo():
            invoice.message_post(
                body=self.env._("Portal access granted to: %s", ", ".join(self.partner_ids.mapped("name"))),
                author_id=user.partner_id.id,
            )
        return {"type": "ir.actions.act_window_close"}
