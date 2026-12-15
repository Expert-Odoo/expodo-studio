{
    "name": "Expodo Studio",
    "summary": "Odoo Studio for Community: customize forms, lists, fields and menus, and build simple apps without code",
    "description": """
Expodo Studio
=============
A free, no-code customization tool for Odoo Community.

* Add and edit fields on existing models (text, number, date, selection,
  checkbox, many2one)
* Drag and drop editor for form and list views
* Create and reorder menus
* Create simple new applications (model, menu, form and list views)

Customizations are stored in the database (``x_`` fields and models,
inherited views), they survive the uninstallation of this module.
""",
    "version": "20.0.1.0.0",
    "category": "Productivity",
    "license": "LGPL-3",
    "author": "Expodo",
    "website": "https://expodo.fr",
    "support": "support@expodo.fr",
    "depends": ["web"],
    "data": [],
    "images": ["static/description/banner.png", "static/description/icon.png"],
    "assets": {
        "web.assets_backend": [
            "expodo_studio/static/src/**/*",
        ],
    },
    "application": False,
    "installable": True,
    "auto_install": False,
}
