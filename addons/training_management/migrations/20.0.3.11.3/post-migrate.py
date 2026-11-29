"""Main menu entry renamed « Mes formations » in French, unless its label was changed in the editor."""

from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    env["website.menu"].search([("url", "=", "/my/trainings")])._training_courses_menu_labels()
