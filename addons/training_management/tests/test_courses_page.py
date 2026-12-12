"""« My courses »: one page per signed-in person, menu entry, landing page and « My account » cards."""

from datetime import timedelta
from unittest.mock import patch

from lxml import html

from odoo import Command
from odoo.tests import HttpCase, new_test_user, tagged
from odoo.tools.translate import load_language

from .test_attendance import AttendanceCase


@tagged("post_install", "-at_install", "training_courses")
class TestCoursesPage(AttendanceCase, HttpCase):
    def outsider(self):
        return new_test_user(self.env, login="courses.outsider", groups="base.group_portal", name="Fictional outsider")

    def page(self, user):
        self.authenticate(user.login, user.login)
        response = self.url_open("/my/trainings")
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response.headers["Cache-Control"])
        return html.fromstring(response.content)

    def test_participant_sees_training_and_attendance_to_sign(self):
        delivery, session, enrollment = self.scheduled()
        tree = self.page(self.portal)
        self.assertEqual(len(tree.xpath("//h1")), 1)
        rows = tree.xpath("//section[@id='courses_trainings']//a[@href='/my/trainings/%s']" % enrollment.id)
        self.assertTrue(rows)
        self.assertIn(
            delivery.program_id.course_id.name, rows[0].text_content(), "the course title, not the training name"
        )
        button = tree.xpath(
            f"//section[@id='courses_trainings']//a[contains(@class, 'btn')][@href='/my/trainings/{enrollment.id}']"
        )
        self.assertTrue(button and button[0].text_content().strip(), "each row ends with a labelled button")
        todo = tree.xpath(f"//section[@id='courses_todo']//a[@href='/my/trainings/{enrollment.id}/attendance']")
        self.assertTrue(todo, "an elapsed half-day without declaration is to sign")
        # The trainer section and its link belong to trainers only.
        self.assertFalse(tree.xpath("//section[@id='courses_sessions']"))
        # Once declared, the half-day leaves the participant's actions and reaches the trainer's.
        key = self.service()._periods(session)[0]["key"]
        self.service()._declare_halfday(
            enrollment.id, key, accepted=True, definition=self.service()._day_definition(session)
        )
        tree = self.page(self.portal)
        self.assertFalse(tree.xpath(f"//a[@href='/my/trainings/{enrollment.id}/attendance']"))
        trainer = self.page(self.portal_b)
        # The trainer's action opens the grid, where he signs the attendance sheet.
        self.assertTrue(
            trainer.xpath(
                f"//section[@id='courses_todo']//a[@href='/my/training-dashboard/{session.delivery_id.id}/attendance']"
            )
        )
        self.assertFalse(trainer.xpath("//section[@id='courses_trainings']"))

    def test_trainer_screen_follows_attendance_per_half_day(self):
        delivery, session, enrollment = self.scheduled()
        dashboard = self.env["training.dashboard.service"].with_user(self.portal_b)

        def view():
            with patch("odoo.fields.Datetime.now", return_value=session.end_at):
                return dashboard._trainer_view(delivery, dashboard._dashboard(delivery.id, state="confirmed")["rows"])

        current = view()
        self.assertTrue(current["instructor"], "the session trainer is shown as leading the training")
        row = current["agenda"][0]
        self.assertTrue(row["periods"])
        self.assertEqual(row["periods"][0]["heading"], "%s:" % row["periods"][0]["label"])
        self.assertTrue(all(p["expected"] for p in row["periods"]), "expected participants drive the half-day status")
        self.assertEqual(row["expected"], len(row["periods"]), "one participant expected per half-day")
        self.assertEqual(row["to_review"], row["expected"])
        self.assertEqual(current["control"][0]["attendance_url"], f"/my/training-dashboard/{delivery.id}/attendance")
        half = current["half_days"][enrollment.id]
        self.assertEqual(half["due"], len(row["periods"]))
        self.assertEqual({code for _label, code in half["lines"]}, {"missing"})
        # A signed half-day stays to review until the trainer validates it.
        key = self.service()._periods(session)[0]["key"]
        self.service()._declare_halfday(
            enrollment.id, key, accepted=True, definition=self.service()._day_definition(session)
        )
        self.assertEqual(view()["half_days"][enrollment.id]["lines"][0][1], "review")

    def test_trainer_sees_upcoming_sessions(self):
        # The fixture session ends at the frozen current time: still listed as current.
        delivery, session, _enrollment = self.scheduled()
        tree = self.page(self.portal_b)
        self.assertTrue(tree.xpath(f"//section[@id='courses_sessions']//a[@href='/my/training-sessions/{session.id}']"))
        # No separate session list any more: the block holds every session and finished training.
        self.assertFalse(tree.xpath("//section[@id='courses_sessions']//a[@href='/my/training-sessions']"))
        self.assertFalse(tree.xpath("//section[contains(@class, 'o_training_courses_links')]"), "no « Other pages »")
        # The session page leads to the single trainer screen of the training (follow-up dashboard).
        self.authenticate(self.portal_b.login, self.portal_b.login)
        response = self.url_open(f"/my/training-sessions/{session.id}")
        self.assertTrue(response.url.split("#")[0].endswith(f"/my/training-dashboard/{delivery.id}"))
        page = html.fromstring(response.content)
        self.assertEqual(
            page.xpath("string(//section[contains(@class, 'o_training_page_banner')]//h1)").strip(),
            delivery.program_id.course_id.name or delivery.program_id.title or delivery.name,
        )
        self.assertTrue(
            page.xpath(
                f"//section[@id='training-schedule']//a[starts-with(@href, '/my/training-dashboard/{delivery.id}/attendance')]"
            )
        )
        self.assertTrue(page.xpath("//section[@id='training-todo']"))
        self.assertTrue(page.xpath("//section[@id='training-participants']//details"))
        if session.meeting_url:
            self.assertTrue(page.xpath(f"//section[@id='training-classroom']//a[@href='{session.meeting_url}']"))

    def test_session_page_without_dashboard_shows_attendance_and_participants(self):
        # Rare case (training of another company than the website's): no follow-up dashboard,
        # the session page itself lists attendance, participants and practical information.
        delivery, session, _enrollment = self.scheduled()
        self.authenticate(self.portal_b.login, self.portal_b.login)
        service = type(self.env["training.dashboard.service"])
        with patch.object(service, "_deliveries", return_value=[]):
            response = self.url_open(f"/my/training-sessions/{session.id}")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.url.endswith(f"/my/training-sessions/{session.id}"))
        page = html.fromstring(response.content)
        self.assertEqual(
            page.xpath("string(//section[contains(@class, 'o_training_page_banner')]//h1)").strip(),
            delivery.program_id.course_id.name or delivery.program_id.title or delivery.name,
        )
        self.assertTrue(
            page.xpath(
                f"//section[@id='session-attendance']//a[starts-with(@href, '/my/training-sessions/{session.id}/attendance')]"
            )
        )
        self.assertTrue(page.xpath("//section[@id='session-participants']"))
        self.assertTrue(page.xpath("//section[@id='training-materials-block']"))

    def test_person_without_course(self):
        outsider = self.outsider()
        navigation = self.env["training.portal.navigation"]
        self.assertFalse(navigation.with_user(outsider)._has_courses())
        tree = self.page(outsider)
        self.assertTrue(tree.xpath("//p[contains(@class, 'o_training_courses_empty')]"))
        self.assertTrue(tree.xpath("//a[@href='/formations']"))

    def test_menu_entry_only_for_people_with_a_course(self):
        self.scheduled()
        website = self.env["website"].search([], order="id", limit=1)
        menus = self.env["website.menu"]
        menus.search([("url", "=", "/my/trainings")]).unlink()
        menus._training_courses_menu()
        menus._training_courses_menu()
        menu = menus.search([("website_id", "=", website.id), ("url", "=", "/my/trainings")])
        self.assertEqual(len(menu), 1, "added once per website")
        self.assertEqual(menu.parent_id, website.menu_id)
        catalogue = website.menu_id.child_id.filtered(
            lambda m: (
                (m.url or "").startswith("/formations")
                or any((c.url or "").startswith("/formations") for c in m.child_id)
            )
        )[:1]
        if catalogue:
            self.assertEqual(menu.sequence, catalogue.sequence + 1, "placed right after the catalogue")
        self.assertTrue(menu.with_user(self.portal).is_visible)
        self.assertTrue(menu.with_user(self.portal_b).is_visible)
        self.assertFalse(menu.with_user(self.outsider()).is_visible)
        self.assertFalse(menu.with_user(self.env.ref("base.public_user")).is_visible)

    def test_landing_page_after_login(self):
        self.scheduled()
        for user, expected in ((self.portal, "/my/trainings"), (self.outsider(), "/my")):
            self.authenticate(None, None)
            login = self.url_open("/web/login")
            csrf = html.fromstring(login.content).xpath("//input[@name='csrf_token']/@value")[0]
            response = self.url_open(
                "/web/login", data={"login": user.login, "password": user.login, "csrf_token": csrf}
            )
            self.assertEqual(response.status_code, 200)
            self.assertTrue(response.url.split("?")[0].endswith(expected), (user.login, response.url))

    def test_account_cards(self):
        self.scheduled()
        counters = {
            "training_course_count": "common_category",
            "training_date_alert_count": "common_category",
        }
        self.authenticate(self.portal.login, self.portal.login)
        values = self.make_jsonrpc_request("/my/counters", {"counters": counters})
        self.assertEqual(values["training_course_count"], 1)
        self.assertEqual(values["training_date_alert_count"], 0)
        home = html.fromstring(self.url_open("/my/home").content)
        # A new signature is drawn at each signing: no « My signature » card any more.
        self.assertFalse(home.xpath("//a[@href='/my/training-signature']"))
        for url in ("/my/trainings", "/my/training-date-alerts"):
            self.assertTrue(home.xpath(f"//div[contains(@class, 'o_portal_index_card')]//a[@href='{url}']"), url)
        outsider = self.outsider()
        self.authenticate(outsider.login, outsider.login)
        values = self.make_jsonrpc_request("/my/counters", {"counters": counters})
        self.assertEqual(values["training_course_count"], 0)

    def test_online_courses_contributed_by_another_module(self):
        outsider = self.outsider()
        row = {
            "label": "Ongoing",
            "ongoing": True,
            "name": "Fictional autonomous course",
            "detail": "Next: fictional lesson",
            "progress": 40,
            "url": "/my/learning/1",
            "button": "Continue",
            "sort": 0,
        }
        Contributions = type(self.env["training.my.courses"])
        with (
            patch.object(Contributions, "_has_courses", lambda self: True),
            patch.object(Contributions, "_online_rows", lambda self: [row]),
        ):
            self.assertTrue(self.env["training.portal.navigation"].with_user(outsider)._has_courses())
            tree = self.page(outsider)
            self.assertTrue(tree.xpath("//section[@id='courses_online']//a[@href='/my/learning/1']"))
            self.assertFalse(tree.xpath("//p[contains(@class, 'o_training_courses_empty')]"))

    def test_menu_entry_is_translated(self):
        load_language(self.cr, "fr_FR")
        menus = self.env["website.menu"]
        menus.search([("url", "=", "/my/trainings")]).unlink()
        menus._training_courses_menu()
        menu = menus.search([("url", "=", "/my/trainings")], limit=1)
        self.assertEqual(menu.with_context(lang="fr_FR").name, "Mes formations")
        self.assertEqual(menu.with_context(lang="en_US").name, "My courses")
        # Former default labels (20.0.3.9.0, 20.0.3.9.1) are renamed; one edited in the site editor is kept.
        for former in ("My training", "Mes cours"):
            menu.with_context(lang="fr_FR").name = former
            menu._training_courses_menu_labels()
            self.assertEqual(menu.with_context(lang="fr_FR").name, "Mes formations")
        menu.with_context(lang="fr_FR").name = "Espace formation"
        menu._training_courses_menu_labels()
        self.assertEqual(menu.with_context(lang="fr_FR").name, "Espace formation")

    def test_supervisor_sees_only_assigned_trainings(self):
        delivery, _session, _enrollment = self.scheduled()
        other, _other_session, _other_enrollment = self.scheduled()
        supervisor = new_test_user(
            self.env,
            login="courses.supervisor",
            groups="base.group_portal,training_management.group_training_supervisor",
            name="Fictional supervisor",
        )
        delivery.sudo().evaluation_supervisor_ids = supervisor
        self.assertTrue(self.env["training.portal.navigation"].with_user(supervisor)._has_courses())
        tree = self.page(supervisor)
        rows = tree.xpath("//section[@id='courses_supervision']//a[contains(@class, 'btn')]/@href")
        self.assertEqual(rows, [f"/my/training-dashboard/{delivery.id}"])
        self.assertNotIn(f"/my/training-dashboard/{other.id}", self.url_open("/my/trainings").text)
        self.assertEqual(self.url_open(f"/my/training-dashboard/{delivery.id}").status_code, 200)
        # A participant or a trainer without the role has no supervision block.
        self.assertFalse(self.page(self.portal).xpath("//section[@id='courses_supervision']"))
        self.assertFalse(self.page(self.portal_b).xpath("//section[@id='courses_supervision']"))

    def test_finished_training_stays_with_read_only_page(self):
        delivery, _session, enrollment = self.scheduled()
        later = enrollment.access_end + timedelta(days=1)
        # The access period is over: the training is no longer active but stays in « My courses ».
        with patch("odoo.fields.Datetime.now", return_value=later):
            self.assertEqual(enrollment.sudo()._effective_state(), "expired")
            tree = self.page(self.portal)
            rows = tree.xpath(f"//section[@id='courses_trainings']//a[@href='/my/trainings/{enrollment.id}']")
            self.assertTrue(rows, "a finished training stays listed")
            self.assertTrue(
                tree.xpath("//section[@id='courses_trainings']//*[contains(@class, 'o_training_course_tag_done')]")
            )
            response = self.url_open(f"/my/trainings/{enrollment.id}")
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response.headers["Cache-Control"])
        page = html.fromstring(response.content)
        self.assertTrue(page.xpath("//div[contains(@class, 'o_training_page_finished')]"))
        self.assertIn(delivery.name, page.text_content())
        self.assertTrue(page.xpath("//section[@id='training-schedule']//table"), "attendance stays readable")
        self.assertTrue(page.xpath("//section[@id='training-documents']"))
        self.assertFalse(page.xpath("//section[@id='training-materials']"), "no materials")
        self.assertFalse(page.xpath("//section[@id='training-activities']"), "no activities")
        self.assertFalse(page.xpath("//a[contains(@href, '/attendance')]"), "nothing left to sign")

    def test_revoked_training_is_not_kept(self):
        _delivery, _session, enrollment = self.scheduled()
        enrollment.action_revoke_access(reason="Fictional revoke")
        with patch("odoo.fields.Datetime.now", return_value=enrollment.sudo().access_end + timedelta(days=1)):
            tree = self.page(self.portal)
            self.assertFalse(tree.xpath(f"//a[@href='/my/trainings/{enrollment.id}']"))
            self.assertEqual(self.url_open(f"/my/trainings/{enrollment.id}").status_code, 404)

    def test_training_page_title_access_and_follow_up(self):
        delivery, _session, enrollment = self.scheduled()
        self.page(self.portal)
        response = self.url_open(f"/my/trainings/{enrollment.id}")
        self.assertEqual(response.status_code, 200)
        page = html.fromstring(response.content)
        self.assertEqual(
            page.xpath("string(//section[contains(@class, 'o_training_page_banner')]//h1)").strip(),
            delivery.program_id.course_id.name,
            "the course name is the title, not the version title",
        )
        self.assertFalse(page.xpath("//section[@id='training-related']"), "no related pages block")
        # #81: offered only once complaints can be received.
        self.assertFalse(page.xpath("//section[@id='training-complaint']"))
        quality = new_test_user(
            self.env,
            login="fictional_complaint_reviewer",
            groups="training_management.group_training_quality",
            company_ids=[Command.set(delivery.company_id.ids)],
            company_id=delivery.company_id.id,
        )
        delivery.company_id.sudo().training_complaint_quality_id = quality
        page = html.fromstring(self.url_open(f"/my/trainings/{enrollment.id}").content)
        complaint = page.xpath("//section[@id='training-complaint']//a/@href")
        self.assertEqual(complaint, [f"/my/training-complaints/new?enrollment_id={enrollment.id}"])
        form = html.fromstring(self.url_open(complaint[0]).content)
        self.assertEqual(form.xpath("//select[@name='enrollment_id']/option[@selected]/@value"), [str(enrollment.id)])
