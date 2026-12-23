# pylint: disable=manifest-required-author  # Independent project, not an OCA module.
{
    "name": "Training LTI",
    "version": "20.0.1.3.0",
    "summary": "Plateforme LTI et intégrations pédagogiques",
    "category": "Services/Training",
    "author": "Training Management contributors",
    "website": "https://github.com/Progideo/training_management",
    "license": "LGPL-3",
    "depends": ["base", "web"],
    "external_dependencies": {
        "python": [
            "packaging",
            "lti1p3platform==0.1.8+neopro.1.gd2df1f6",
            "PyJWT>=2.10.1,<3",
            "jwcrypto>=1.5.6,<2",
            "cryptography",
            "typing_extensions>=4.8",
            "requests",
        ]
    },
    "data": ["security/groups.xml", "security/ir.access.csv", "views/config.xml"],
    "pre_init_hook": "pre_init_hook",
}
