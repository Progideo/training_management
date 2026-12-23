# pylint: disable=manifest-required-author  # Independent project, not an OCA module.
{
    "name": "Training Management LTI",
    "version": "20.0.1.5.0",
    "summary": "Plateforme LTI et intégrations pédagogiques",
    "category": "Services/Training",
    "author": "Training Management contributors",
    "website": "https://github.com/Progideo/training_management",
    "license": "LGPL-3",
    "depends": ["training_lti", "training_management"],
    "data": ["security/ir.access.csv", "views/workshop.xml"],
}
