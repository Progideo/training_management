from odoo import api, models
from odoo.exceptions import AccessError
from odoo.tools import SQL

from .training_deletion import may_delete_evidence, require_evidence_deletion

# Native models holding training evidence, deleted with their dossier.
EVIDENCE_NATIVE_MODELS = ("survey.user_input",)


class TrainingDossierDeletion(models.AbstractModel):
    _name = "training.dossier.deletion"
    _description = "Deletion of a Finished Training Dossier"

    def action_training_delete_dossier(self):
        """Delete finished dossiers with the training evidence depending on them, deepest first.

        Meant for an administrator, by hand or from an automated action he configured
        (conservation configurée, 22 November 2026). Native records (sales, invoices,
        leads) are never deleted: when one still references the dossier, the database
        refuses and nothing is deleted.
        """
        if not may_delete_evidence(self.env):
            raise AccessError(self.env._("Only an administrator can delete a dossier."))
        require_evidence_deletion(self, self.env._("Keep this dossier and its evidence."))
        ordered = self.sudo().with_context(active_test=False)._training_dossier_records()
        self._training_break_cycles(ordered)
        for records in ordered:
            records.exists().unlink()
        # Back to the list: the deleted record cannot stay displayed.
        return self._training_list_action()

    @api.private
    def _training_list_action(self):
        """The list of the model's menu (translated title, usual filters), else a plain list."""
        windows = (
            self.env["ir.actions.act_window"]
            .sudo()
            .search([("res_model", "=", self._name), ("res_id", "=", False), ("view_mode", "like", "list")])
        )
        menus = (
            self.env["ir.ui.menu"]
            .sudo()
            .search([("action", "in", [f"ir.actions.act_window,{window.id}" for window in windows])], order="id")
        )
        if menus:
            action = menus[0].action._get_action_dict()
            action["target"] = "main"
            return action
        return {
            "type": "ir.actions.act_window",
            "name": self.env["ir.model"]._get(self._name).name,
            "res_model": self._name,
            "view_mode": "list,form",
            "views": [[False, "list"], [False, "form"]],
            "target": "main",
        }

    @api.private
    def _training_break_cycles(self, ordered):
        """Clear optional links between records deleted together (two evidence rows may reference each other)."""
        doomed = {}
        for records in ordered:
            doomed.setdefault(records._name, set()).update(records.ids)
        self.env.flush_all()
        for records in ordered:
            for field in records._fields.values():
                targets = doomed.get(getattr(field, "comodel_name", None))
                if field.type != "many2one" or not field.store or field.required or not targets:
                    continue
                self.env.cr.execute(
                    SQL(
                        "UPDATE %s SET %s = NULL WHERE id IN %s AND %s IN %s",
                        SQL.identifier(records._table),
                        SQL.identifier(field.name),
                        tuple(records.ids),
                        SQL.identifier(field.name),
                        tuple(targets),
                    )
                )
            records.invalidate_recordset()

    @api.private
    def _training_dossier_records(self):
        """Recordsets to delete with ``self``: dependents first, ``self`` last."""
        dependents = {}

        def fields_to(model_name):
            if model_name not in dependents:
                dependents[model_name] = [
                    (name, field.name)
                    for name, model in self.env.registry.items()
                    if not model._abstract
                    and not model._transient
                    and name != model_name
                    and (name.startswith("training.") or name in EVIDENCE_NATIVE_MODELS)
                    for field in model._fields.values()
                    if field.type == "many2one"
                    and field.store
                    and field.comodel_name == model_name
                    and field.ondelete != "set null"
                ]
            return dependents[model_name]

        ordered, seen = [], set()

        def visit(records):
            records = records.browse([rid for rid in records.ids if (records._name, rid) not in seen])
            if not records:
                return
            seen.update((records._name, rid) for rid in records.ids)
            for model_name, field_name in fields_to(records._name):
                visit(records.env[model_name].search([(field_name, "in", records.ids)]))
            ordered.append(records)

        visit(self)
        return ordered
