"""« My signature » card retired: a new signature is drawn at each signing.

The card is hidden rather than deleted, so its stored image file stays as it is
(the DEV delivery checks that existing files are kept)."""


def migrate(cr, version):
    cr.execute(
        """
        UPDATE portal_entry e
           SET show_in_portal = FALSE, placeholder_count = NULL
          FROM ir_model_data d
         WHERE d.model = 'portal.entry' AND d.res_id = e.id
           AND d.module = 'training_management' AND d.name = 'portal_entry_signature'
        """
    )
