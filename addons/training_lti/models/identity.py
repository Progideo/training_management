from uuid import uuid4
from odoo import api, fields, models


class Subject(models.Model):
    _name = "training.lti.subject"
    _description = "Identité pseudonyme par client LTI"
    _log_access = False
    tool_id = fields.Many2one("training.lti.tool", required=True, ondelete="cascade")
    user_id = fields.Many2one("res.users", required=True, ondelete="cascade")
    opaque = fields.Char(required=True)
    _single = models.Constraint("UNIQUE(tool_id,user_id)", "Identité déjà attribuée.")
    _unique = models.Constraint("UNIQUE(opaque)", "Identité déjà utilisée.")

    @api.model
    def _for_tool(self, tool, user):
        self.env.cr.execute(
            "SELECT opaque FROM training_lti_subject WHERE tool_id=%s AND user_id=%s", [tool.id, user.id]
        )
        row = self.env.cr.fetchone()
        if row:
            return row[0]
        self.env.cr.execute(
            """
            INSERT INTO training_lti_subject (tool_id,user_id,opaque) VALUES (%s,%s,%s)
            ON CONFLICT (tool_id,user_id) DO UPDATE SET opaque=training_lti_subject.opaque RETURNING opaque
        """,
            [tool.id, user.id, uuid4().hex],
        )
        return self.env.cr.fetchone()[0]


class LaunchEvent(models.Model):
    """Short-lived technical events. Never store personal identities or OIDC parameters."""

    _name = "training.lti.event"
    _description = "Trace technique LTI"
    _order = "id desc"
    _rec_name = "reference"
    _log_access = False

    company_id = fields.Many2one("res.company", string="Société", required=True, ondelete="cascade")
    reference = fields.Char("Référence", required=True, index=True)
    event_at = fields.Datetime("Date", required=True, default=fields.Datetime.now, index=True)
    step = fields.Selection([("init", "Départ"), ("authorize", "Autorisation")], string="Étape", required=True)
    outcome = fields.Selection(
        [
            ("issued", "Formulaire émis"),
            ("disabled", "Accès ou ressource indisponible"),
            ("invalid", "Demande refusée"),
            ("busy", "Accès concurrent"),
            ("config", "Configuration à vérifier"),
        ],
        string="Résultat technique",
        required=True,
    )

    @api.autovacuum
    def _purge(self):
        self.env.cr.execute("""
            DELETE FROM training_lti_event WHERE id IN (
                SELECT id FROM training_lti_event
                WHERE event_at < (clock_timestamp() AT TIME ZONE 'UTC') - interval '14 days'
                ORDER BY event_at LIMIT 5000 FOR UPDATE SKIP LOCKED
            )
        """)
        return self.env.cr.rowcount, int(self.env.cr.rowcount == 5000)
