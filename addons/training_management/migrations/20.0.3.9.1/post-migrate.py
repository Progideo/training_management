"""« My courses »: translate the main menu entries added by 20.0.3.9.0 and place them after the catalogue."""

from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    menus = env["website.menu"].search([("url", "=", "/my/trainings")])
    menus._training_courses_menu_labels()
    menus._training_courses_menu_position()
