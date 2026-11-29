from odoo import api, models

COURSES_URL = "/my/trainings"


class WebsiteMenu(models.Model):
    _inherit = "website.menu"

    def _compute_visible(self):
        res = super()._compute_visible()
        courses = self.filtered(lambda menu: menu.is_visible and menu.url == COURSES_URL)
        if courses:
            # « My trainings » only for a signed-in person who has a course; the page itself
            # stays reachable and authorizes every row.
            courses.is_visible = self.env["training.portal.navigation"]._has_courses()
        return res

    @api.model
    def _training_courses_menu(self):
        """Add « My trainings » to the main menu of each website lacking it, in every installed language.

        Run once at installation and by the 20.0.3.9.0 migration: a menu removed by the
        site editor is not added back by later updates.
        """
        for website in self.env["website"].search([], limit=None):
            if not website.menu_id or self.search_count([("website_id", "=", website.id), ("url", "=", COURSES_URL)]):
                continue
            menu = self.create(
                {
                    "name": self.env._("My trainings"),
                    "url": COURSES_URL,
                    "parent_id": website.menu_id.id,
                    "website_id": website.id,
                    "sequence": self._training_courses_sequence(website),
                }
            )
            menu._training_courses_menu_labels()

    @api.model
    def _training_courses_sequence(self, website):
        """Right after the main menu entry leading to the training catalogue, else at the end."""
        for menu in website.menu_id.child_id:
            if (menu.url or "").startswith("/formations") or any(
                (child.url or "").startswith("/formations") for child in menu.child_id
            ):
                return menu.sequence + 1
        return 90

    def _training_courses_menu_position(self):
        """Move entries still at the former default position (20.0.3.9.0) after the catalogue."""
        for menu in self.filtered(lambda m: m.sequence == 90 and m.website_id and m.parent_id == m.website_id.menu_id):
            menu.sequence = self._training_courses_sequence(menu.website_id)

    def _training_courses_menu_labels(self):
        """Translate the entry in every installed language, keeping a label changed in the editor.

        Former default labels (« My training », « My courses ») are replaced by « My trainings ».
        """
        for code, _name in self.env["res.lang"].get_installed():
            env = self.with_context(lang=code).env
            label = env._("My trainings")
            former = ("My training", "My courses", "My trainings", env._("My courses"), label)
            for menu in self.with_context(lang=code):
                if menu.name in former:
                    menu.name = label
