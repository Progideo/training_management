from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import parse_qsl, urlencode, urlsplit
from uuid import uuid4

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from odoo.tests import tagged, HttpCase
from odoo import Command
from lxml import html
from odoo.addons.training_lti.controllers import origin as platform_origin
from odoo.exceptions import AccessError, ValidationError
from odoo.addons.training_management.tests.test_learning import LearningCase
from odoo.addons.training_lti import protocol


@tagged("post_install", "-at_install")
class TestD00Tutor(LearningCase, HttpCase):
    def workshop(self, delivery, activity):
        org = delivery.company_id
        origin = "https://formation.example.org"
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        mock = patch.object(protocol, "KEY_DIR", tmp.name)
        mock.start()
        self.addCleanup(mock.stop)
        issuer = self.env["training.lti.issuer"].sudo().create(dict(origin=origin, company_id=org.id))
        key = Path(issuer.next_file)
        key.touch(mode=0o600)
        key.write_bytes(
            rsa.generate_private_key(public_exponent=65537, key_size=2048).private_bytes(
                serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
            )
        )
        issuer.action_stage()
        issuer.action_rotate()
        issuer.write({"enabled": True})
        url = "https://tool.example.org/launch"
        tool = (
            self.env["training.lti.tool"]
            .sudo()
            .create(
                dict(
                    name="Outil",
                    issuer_id=issuer.id,
                    company_id=org.id,
                    client_id="demo",
                    login_url="https://tool.example.org/login",
                    redirects=url,
                    enabled=True,
                )
            )
        )
        dep = (
            self.env["training.lti.deployment"]
            .sudo()
            .create(
                dict(name="Test", tool_id=tool.id, company_id=org.id, deployment_id="demo", target=url, enabled=True)
            )
        )
        link = (
            self.env["training.lti.binding"]
            .with_user(self.coordinator)
            .create(dict(activity_id=activity.id, company_id=org.id, deployment_id=dep.id))
        )
        return issuer, tool, dep, link, url, origin

    def test_two_roles(self):
        delivery, activity, member = self.setup_learning()
        issuer, tool, dep, link, url, origin = self.workshop(delivery, activity)

        def start(user, mode):
            channel = self.env["training.lti.launch"].with_user(user)
            sid = uuid4().hex
            query = dict(parse_qsl(urlsplit(channel._begin(mode, member.id, link.id, sid, origin)).query))
            pairs = list(
                dict(
                    protocol.FIXED,
                    client_id="demo",
                    redirect_uri=url,
                    state="state",
                    nonce=uuid4().hex,
                    login_hint=query["login_hint"],
                    lti_message_hint=query["lti_message_hint"],
                ).items()
            )
            return lambda: channel._finish(pairs, sid, origin)

        for actor, mode in [(self.portal, "tm_tutor"), (self.peer, "tm_tutor"), (self.portal_b, "tm")]:
            with self.assertRaises(AccessError):
                start(actor, mode)
        subjects = set()
        for actor, mode, expected in [
            (self.portal, "tm", protocol.LEARNER),
            (self.portal_b, "tm_tutor", protocol.INSTRUCTOR),
        ]:
            finish = start(actor, mode)
            claims = jwt.decode(
                finish()["id_token"],
                jwt.PyJWK.from_dict(issuer._jwks()["keys"][0]).key,
                algorithms=["RS256"],
                audience="demo",
                issuer=origin,
            )
            prefix = "https://purl.imsglobal.org/spec/lti/claim/"
            self.assertEqual(claims[prefix + "roles"], [expected])
            self.assertEqual(claims[prefix + "resource_link"]["id"], link.link)
            subjects.add(claims["sub"])
            with self.assertRaises(protocol.Refused):
                finish()
        self.assertEqual(len(subjects), 2)
        pending = start(self.portal_b, "tm_tutor")
        member.with_user(self.coordinator).write({"learning_tutor_id": self.peer.id})
        with self.assertRaises(AccessError):
            pending()

    def test_d04_configuration(self):
        delivery, activity, enrollment = self.setup_learning()
        coordinator = activity.with_user(self.coordinator)
        action = coordinator.action_lti_workshop()
        self.assertEqual(action["context"]["default_activity_id"], activity.id)
        _, _, dep, link, _, _ = self.workshop(delivery, activity)
        self.assertEqual(coordinator.action_lti_workshop()["res_id"], link.id)
        for actor in (self.portal, self.portal_b, self.peer):
            with self.assertRaises(AccessError):
                link.with_user(actor).check_access("read")
            with self.assertRaises(AccessError):
                activity.with_user(actor).action_lti_workshop()
        for vals in ({"link": "fake"}, {"deployment_id": dep.id}, {"revision": "fake"}):
            with self.assertRaises(AccessError):
                link.write(vals)
        with self.assertRaises(AccessError):
            link.check_access("unlink")
        before = link.revision
        link.write({"enabled": False})
        self.assertNotEqual(link.revision, before)
        member = self.service()._enrollment(enrollment.id)
        self.assertEqual(self.service()._rows(member)[0]["lti_workshop"], "disabled")
        link.write({"enabled": True})
        self.assertEqual(self.service()._rows(member)[0]["lti_workshop"], "ready")

    def test_d04_prerequisite(self):
        delivery = self.delivery(learning_tutor_id=self.portal_b.id)
        first = self.activity(delivery)
        lab = self.activity(delivery, criterion="submission", dependency_ids=[Command.set(first.ids)])
        _, _, dep, link, _, origin = self.workshop(delivery, lab)
        member = self.opened(delivery)
        launch = self.env["training.lti.launch"].with_user(self.portal)
        args = ("tm", member.id, link.id, "s", origin)
        with self.assertRaises(ValidationError):
            launch._begin(*args)
        self.service()._declare(member.id, first.id)
        with self.assertRaises(ValidationError):
            first.with_user(self.coordinator).action_lti_workshop()
        self.assertTrue(launch._begin(*args))
        dep.write({"enabled": False})
        with self.assertRaises(protocol.Refused):
            launch._begin(*args)
        self.assertFalse(self.service()._progress(member, lab))

    def test_d04_http(self):
        delivery, activity, member = self.setup_learning()
        issuer, tool, _, link, callback, origin = self.workshop(delivery, activity)
        path = f"/my/trainings/{member.id}"
        start = path + f"/lti/{activity.id}/start"
        self.authenticate(self.portal.login, self.portal.login)
        with patch.object(platform_origin, "canonical", return_value=origin):
            page = self.url_open(path)
            self.assertEqual(page.status_code, 200)
            forms = html.fromstring(page.content).xpath("//form[@action=$url]", url=start)
            self.assertEqual(len(forms), 1)
            self.assertEqual(forms[0].get("target"), "_blank")
            data = dict(forms[0].form_values())
            self.assertIn("csrf_token", data)
            self.assertIn(self.url_open(start).status_code, (404, 405))
            self.assertEqual(self.url_open(start, data=dict(data, role="Instructor")).status_code, 403)

            def begin():
                response = self.url_open(start, data=data)
                self.assertEqual(response.status_code, 200)
                self.assertIn("no-store", response.headers["Cache-Control"])
                form = html.fromstring(response.content).forms[0]
                self.assertEqual(form.action, tool.login_url)
                hints = dict(form.form_values())
                return "/training/lti/authorize?" + urlencode(
                    dict(
                        protocol.FIXED,
                        state="ok",
                        nonce=uuid4().hex,
                        client_id=tool.client_id,
                        redirect_uri=callback,
                        login_hint=hints["login_hint"],
                        lti_message_hint=hints["lti_message_hint"],
                    )
                )

            route = begin()
            response = self.url_open(route)
            self.assertEqual(response.status_code, 200)
            form = html.fromstring(response.content).forms[0]
            self.assertEqual(form.action, callback)
            claims = jwt.decode(
                dict(form.form_values())["id_token"],
                jwt.PyJWK.from_dict(issuer._jwks()["keys"][0]).key,
                algorithms=["RS256"],
                issuer=origin,
                audience=tool.client_id,
            )
            prefix = "https://purl.imsglobal.org/spec/lti/claim/"
            self.assertEqual(claims[prefix + "roles"], [protocol.LEARNER])
            self.assertEqual(claims[prefix + "resource_link"]["id"], link.link)
            self.assertEqual(self.url_open(route).status_code, 403)
            pending = begin()
            link.write({"enabled": False})
            self.assertNotIn(start, self.url_open(path).text)
            self.assertEqual(self.url_open(start, data=data).status_code, 403)
            link.write({"enabled": True})
            self.assertEqual(self.url_open(pending).status_code, 403)
            self.assertFalse(self.service()._progress(member, activity))
            self.authenticate(self.portal_b.login, self.portal_b.login)
            tutor_page = self.url_open(f"/my/training-tutoring/{member.id}")
            self.assertEqual(tutor_page.status_code, 200)
            self.assertNotIn(start, tutor_page.text)
            self.assertEqual(self.url_open(start, data={"csrf_token": self.csrf_token()}).status_code, 403)
            self.authenticate(self.peer.login, self.peer.login)
            self.assertEqual(self.url_open(start, data={"csrf_token": self.csrf_token()}).status_code, 403)

    def test_d04_suspend(self):
        delivery, activity, member = self.setup_learning()
        _, _, _, link, _, origin = self.workshop(delivery, activity)
        launch = self.env["training.lti.launch"].with_user(self.portal)
        args = ("tm", member.id, link.id, "s", origin)
        self.assertTrue(launch._begin(*args))
        member.action_suspend_access(reason="Fictional suspension")
        with self.assertRaises(AccessError):
            launch._begin(*args)

    def _demo(self, member, link, actor=None):
        launch = self.env["training.lti.launch"].with_user(actor or self.portal_b)
        session = uuid4().hex
        dep = link.sudo().deployment_id
        origin = dep.tool_id.issuer_id.origin
        url = launch._begin("tm_tutor", member.id, link.id, session, origin)
        hints = dict(parse_qsl(urlsplit(url).query))
        pairs = dict(
            protocol.FIXED,
            client_id=dep.tool_id.client_id,
            redirect_uri=dep.target,
            state="demo",
            nonce=uuid4().hex,
            login_hint=hints["login_hint"],
            lti_message_hint=hints["lti_message_hint"],
        )
        return lambda: launch._finish(list(pairs.items()), session, origin)

    def test_d05_portal(self):
        delivery, activity, member = self.setup_learning()
        issuer, tool, _, link, callback, origin = self.workshop(delivery, activity)
        path = f"/my/training-tutoring/{member.id}"
        start = path + f"/lti/{activity.id}/demo"
        with patch.object(platform_origin, "canonical", return_value=origin):
            for actor in (self.portal, self.peer):
                self.authenticate(actor.login, actor.login)
                self.assertEqual(self.url_open(start, data={"csrf_token": self.csrf_token()}).status_code, 403)
            self.authenticate(self.portal_b.login, self.portal_b.login)
            page = self.url_open(path)
            self.assertEqual(page.status_code, 200)
            self.assertIn("no-store", page.headers["Cache-Control"])
            forms = html.fromstring(page.content).xpath("//form[@action=$url]", url=start)
            self.assertEqual(len(forms), 1)
            self.assertEqual(forms[0].get("target"), "_blank")
            data = dict(forms[0].form_values())
            self.assertEqual(set(data), {"csrf_token"})
            self.assertIn(self.url_open(start).status_code, (404, 405))
            self.assertEqual(self.url_open(start, data=dict(data, role="Learner")).status_code, 403)
            self.assertEqual(self.url_open(start + "?source=tm", data=data).status_code, 403)

            def begin():
                resp = self.url_open(start, data=data)
                self.assertEqual(resp.status_code, 200)
                self.assertIn("no-store", resp.headers["Cache-Control"])
                form = html.fromstring(resp.content).forms[0]
                self.assertEqual(form.action, tool.login_url)
                hints = dict(form.form_values())
                return "/training/lti/authorize?" + urlencode(
                    dict(
                        protocol.FIXED,
                        state="demo",
                        nonce=uuid4().hex,
                        client_id=tool.client_id,
                        redirect_uri=callback,
                        login_hint=hints["login_hint"],
                        lti_message_hint=hints["lti_message_hint"],
                    )
                )

            route = begin()
            response = self.url_open(route)
            self.assertEqual(response.status_code, 200)
            form = html.fromstring(response.content).forms[0]
            self.assertEqual(form.action, callback)
            claims = jwt.decode(
                dict(form.form_values())["id_token"],
                jwt.PyJWK.from_dict(issuer._jwks()["keys"][0]).key,
                algorithms=["RS256"],
                issuer=origin,
                audience=tool.client_id,
            )
            prefix = "https://purl.imsglobal.org/spec/lti/claim/"
            self.assertEqual(claims[prefix + "roles"], [protocol.INSTRUCTOR])
            self.assertEqual(claims[prefix + "resource_link"]["id"], link.link)
            subjects = self.env["training.lti.subject"]
            self.assertEqual(claims["sub"], subjects._for_tool(tool, self.portal_b))
            self.assertNotEqual(claims["sub"], subjects._for_tool(tool, self.portal))
            self.assertFalse({"name", "email", "given_name", "family_name", prefix + "custom"} & claims.keys())
            self.assertEqual(self.url_open(route).status_code, 403)
            pending = begin()
            member.with_user(self.coordinator).write({"learning_tutor_id": self.peer.id})
            self.assertEqual(self.url_open(pending).status_code, 403)
            self.assertEqual(self.url_open(start, data=data).status_code, 403)
            self.assertEqual(self.url_open(path).status_code, 404)
            self.assertFalse(self.service()._progress(member, activity))

    def test_d05_reassignment(self):
        delivery, activity, member = self.setup_learning()
        _, _, _, link, _, _ = self.workshop(delivery, activity)
        pending = self._demo(member, link)
        member.write({"learning_tutor_id": self.peer.id})
        with self.assertRaises(AccessError):
            self._demo(member, link)
        self.assertTrue(self._demo(member, link, self.peer)()["id_token"])
        member.write({"learning_tutor_id": False})
        with self.assertRaises(protocol.Refused):
            pending()
        self.assertTrue(self._demo(member, link)()["id_token"])
        pending = self._demo(member, link)
        delivery.write({"learning_tutor_id": False})
        with self.assertRaises(AccessError):
            pending()

    def test_d05_suspended(self):
        delivery, activity, member = self.setup_learning()
        _, _, _, link, _, _ = self.workshop(delivery, activity)
        pending = self._demo(member, link)
        member.action_suspend_access(reason="Fictional suspension")
        with self.assertRaises(AccessError):
            pending()
        with self.assertRaises(AccessError):
            self._demo(member, link)
        service = self.service(self.portal_b)
        enrollment = service._enrollment(member.id, tutor=True)
        self.assertNotIn("lti_demo", service._rows(enrollment)[0])

    def test_d05_closed(self):
        delivery, activity, member = self.setup_learning()
        _, _, _, link, _, _ = self.workshop(delivery, activity)
        pending = self._demo(member, link)
        delivery.action_confirm(reason="Fictional session")
        delivery.action_start()
        delivery.action_deliver()
        delivery.action_close(reason="Fictional closure")
        with self.assertRaises(AccessError):
            pending()
        with self.assertRaises(AccessError):
            self._demo(member, link)

    def test_d05_scope(self):
        delivery = self.delivery(learning_tutor_id=self.portal_b.id)
        first = self.activity(delivery)
        lab = self.activity(delivery, criterion="validation", dependency_ids=[Command.set(first.ids)])
        _, _, _, link, _, origin = self.workshop(delivery, lab)
        member = self.opened(delivery)
        with self.assertRaises(ValidationError):
            self.env["training.lti.launch"].with_user(self.portal)._begin("tm", member.id, link.id, "s", origin)
        self.assertTrue(self._demo(member, link)()["id_token"])
        self.assertFalse(self.service()._progress(member, first))
        self.assertFalse(self.service()._progress(member, lab))
        other = self.opened(self.delivery(learning_tutor_id=self.portal_b.id))
        with self.assertRaises(AccessError):
            self._demo(other, link)
        pending = self._demo(member, link)
        link.write({"enabled": False})
        with self.assertRaises(AccessError):
            pending()
        link.write({"enabled": True})
        with self.assertRaises(protocol.Refused):
            pending()

    def test_d05_same_account(self):
        delivery, activity, member = self.setup_learning()
        _, _, _, link, _, _ = self.workshop(delivery, activity)
        pending = self._demo(member, link)
        self.enrollment(delivery, participant_id=self.portal_b.partner_id.id, user_id=self.portal_b.id)
        with self.assertRaises(AccessError):
            pending()
        with self.assertRaises(AccessError):
            self._demo(member, link)

    def test_d05_two_participants(self):
        delivery, activity, first = self.setup_learning()
        issuer, tool, _, link, _, _ = self.workshop(delivery, activity)
        second = self.enrollment(delivery, participant_id=self.peer.partner_id.id, user_id=self.peer.id)
        second.action_validate_prerequisites(reason="Fictional review")
        second.action_confirm()
        second.action_authorize(reason="Fictional authorization")
        second.action_open_access(reason="Fictional opening")
        one, two = self._demo(first, link), self._demo(second, link)
        subjects = self.env["training.lti.subject"]
        tutor = subjects._for_tool(tool, self.portal_b)
        self.assertEqual(len({tutor, subjects._for_tool(tool, self.portal), subjects._for_tool(tool, self.peer)}), 3)
        key = jwt.PyJWK.from_dict(issuer._jwks()["keys"][0]).key
        for finish in (two, one):
            claims = jwt.decode(
                finish()["id_token"], key, algorithms=["RS256"], issuer=issuer.origin, audience=tool.client_id
            )
            self.assertEqual(claims["sub"], tutor)
            self.assertEqual(claims["https://purl.imsglobal.org/spec/lti/claim/resource_link"]["id"], link.link)
        self.assertFalse(self.service()._progress(first, activity))
        self.assertFalse(self.service()._progress(second, activity))

    def _work_page(self, user, member, tutor=False):
        self.authenticate(user.login, user.login)
        prefix = "training-tutoring" if tutor else "trainings"
        response = self.url_open(f"/my/{prefix}/{member.id}")
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response.headers["Cache-Control"])
        return html.fromstring(response.content)

    def _review(self, entry):
        page = self._work_page(self.portal_b, entry.enrollment_id, tutor=True)
        target = f"learning-entry-{entry.id}"
        self.assertEqual(page.xpath("//div[contains(@class,'o_lti_review')]/a/@href"), ["#" + target])
        nodes = page.xpath("//*[@id=$target]", target=target)
        self.assertEqual(len(nodes), 1)
        if entry.filename:
            urls = nodes[0].xpath(".//a[normalize-space(.)=$name]/@href", name=entry.filename)
            self.assertEqual(len(urls), 1)
            response = self.url_open(urls[0])
            self.assertEqual(response.status_code, 200)
            self.assertIn("no-store", response.headers["Cache-Control"])
            self.assertEqual(response.content, entry.data.content)
            return urls[0]

    def test_d06_handoff_http(self):
        from io import BytesIO
        from hashlib import sha256

        delivery, activity, member = self.setup_learning()
        self.workshop(delivery, activity)
        page = self._work_page(self.portal, member)
        self.assertEqual(len(page.xpath("//div[contains(@class,'o_lti_handoff')]")), 1)
        # The native portal nests its hidden fields inside a details element.
        forms = page.xpath(
            "//form[.//input[@name='kind' and @value='submission'] and .//input[@name='activity_id' and @value=$aid]]",
            aid=str(activity.id),
        )
        self.assertEqual(len(forms), 1)
        form = forms[0]
        self.assertEqual(form.get("action"), f"/my/trainings/{member.id}/learning")
        values = {node.get("name"): node.get("value", "") for node in form.xpath(".//input[@type='hidden']")}
        data = b'<definitions xmlns="http://www.omg.org/spec/BPMN/20100524/MODEL" targetNamespace="urn:d06"><process id="M03"/></definitions>'

        def submit():
            return self.url_open(
                form.get("action"),
                data=values,
                allow_redirects=False,
                files={"file": ("M03.bpmn", BytesIO(data), "application/octet-stream")},
            )

        for _ in range(2):
            self.assertEqual(submit().status_code, 303)
        entries = (
            self.env["training.learning.entry"]
            .sudo()
            .search([("enrollment_id", "=", member.id), ("activity_id", "=", activity.id), ("kind", "=", "submission")])
        )
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries.create_uid, self.portal)
        self.assertEqual(entries.filename, "M03.bpmn")
        self.assertEqual(entries.sha256, sha256(data).hexdigest())
        progress = self.service()._progress(member, activity)
        self.assertEqual(progress.state, "submitted")
        self.assertFalse(progress.completed)
        self._review(entries)

    def test_d06_versions(self):
        delivery, activity, member = self.setup_learning()
        self.workshop(delivery, activity)
        first = self.post(member, activity_id=activity.id, filename="first.txt", data=b"first")
        self._review(first)
        self.post(
            member, kind="correction", activity_id=activity.id, decision="changes", revision=1, parent_id=first.id
        )
        self._review(first)
        second = self.post(
            member, activity_id=activity.id, revision=2, parent_id=first.id, filename="second.txt", data=b"second"
        )
        self._review(second)
        self.assertEqual(first.data.content, b"first")
        with self.assertRaises(ValidationError):
            self.post(
                member, kind="correction", activity_id=activity.id, decision="accepted", revision=1, parent_id=first.id
            )
        self.assertFalse(self.service()._progress(member, activity).completed)

    def test_d06_private(self):
        delivery, activity, member = self.setup_learning()
        self.workshop(delivery, activity)
        entry = self.post(member, activity_id=activity.id, filename="private.txt", data=b"private")
        url = self._review(entry)
        self.authenticate(self.peer.login, self.peer.login)
        self.assertEqual(self.url_open(url).status_code, 404)
        member.with_user(self.coordinator).write({"learning_tutor_id": self.peer.id})
        self.authenticate(self.portal_b.login, self.portal_b.login)
        self.assertEqual(self.url_open(url).status_code, 404)
        self._work_page(self.peer, member, tutor=True)
        self.assertEqual(self.url_open(url).content, b"private")

    def test_d06_fallback(self):
        delivery, activity, member = self.setup_learning()
        page = self._work_page(self.portal, member)
        self.assertFalse(page.xpath("//div[contains(@class,'o_lti_handoff')]"))
        _, _, _, link, _, _ = self.workshop(delivery, activity)
        link.write({"enabled": False})
        page = self._work_page(self.portal, member)
        self.assertTrue(page.xpath("//div[contains(@class,'o_lti_handoff')]"))
        self.assertFalse(page.xpath("//form[contains(@action,'/lti/')]"))
        entry = self.post(member, activity_id=activity.id)
        self._review(entry)
