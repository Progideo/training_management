"""Routes selected by trusted adapters. No provider or role from the HTTP request."""

from odoo import api, models
from .. import protocol


class Launch(models.AbstractModel):
    _name = "training.lti.launch"
    _description = "Lancement partagé LTI"

    @api.private
    def _resolve(self, source, grant, resource, session, origin):
        raise protocol.Refused()

    @api.private
    def _launch_context(self, source, grant, resource, session, origin):
        role = {"el": protocol.LEARNER, "tm": protocol.LEARNER, "tm_tutor": protocol.INSTRUCTOR}.get(source)
        protocol.require(role and session and self.env.uid and not self.env.su)
        dep, args = self._resolve(source, grant, resource, session, origin)
        company, user, sid, evidence, revision, link = args
        protocol.require(user.id == self.env.uid and sid == session and company in user.company_ids)
        dep.flush_recordset(["enabled", "tool_id"])
        dep.tool_id.flush_recordset(["enabled", "issuer_id"])
        dep.tool_id.issuer_id.flush_recordset(["enabled", "origin"])
        # Shared locks allow parallel launches and serialize administrative revocations.
        self.env.cr.execute(
            """
            SELECT d.id FROM training_lti_deployment d
            JOIN training_lti_tool t ON t.id=d.tool_id
            JOIN training_lti_issuer i ON i.id=t.issuer_id
            WHERE d.id=%s AND d.enabled AND t.enabled AND i.enabled AND i.origin=%s
            FOR SHARE OF d,t,i
        """,
            [dep.id, origin],
        )
        protocol.require(self.env.cr.fetchone())
        bound = protocol.digest(source, role, str(grant), str(resource), evidence)
        return dep, (company, user, sid, bound, revision, link), role

    @api.private
    def _begin(self, source, grant, resource, session, origin):
        dep, args, _role = self._launch_context(source, grant, resource, session, origin)
        return dep._initiate(*args, route=(session, source, grant, resource))

    @api.private
    def _finish(self, pairs, session, origin):
        protocol.require(len(pairs) == 10 and len(dict(pairs)) == 10)
        hints = dict(pairs)
        route = self.env["training.lti.replay"]._locate(session, hints.get("login_hint"), hints.get("lti_message_hint"))
        dep, args, role = self._launch_context(*route, session, origin)
        subject = self.env["training.lti.subject"]._for_tool(dep.tool_id, self.env.user)
        return dep._authorize(*args, subject, pairs, role=role)
