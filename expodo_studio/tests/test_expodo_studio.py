from lxml import etree

from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestExpodoStudio(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Studio = cls.env["expodo.studio"]

    def _arch(self, model, view_type):
        data = self.Studio.get_editor_data(model, view_type)
        return data, etree.fromstring(data["arch"])

    # fields and views ------------------------------------------------------

    def test_create_field_and_add_it_to_the_form(self):
        name = self.Studio.create_field("res.partner", {"ttype": "char", "label": "Shoe size"})
        self.assertEqual(name, "x_studio_shoe_size")
        self.assertIn(name, self.env["res.partner"]._fields)
        data, arch = self._arch("res.partner", "form")
        self.assertFalse(arch.xpath(f"//field[@name='{name}']"))
        self.Studio.apply_view_operation("res.partner", "form", data["view_id"], {
            "type": "add_field", "field": name, "target": [], "position": "inside",
        })
        _data, arch = self._arch("res.partner", "form")
        self.assertTrue(arch.xpath(f"//field[@name='{name}']"))

    def _path(self, arch, node):
        path = []
        while node is not arch:
            parent = node.getparent()
            path.insert(0, [child for child in parent if isinstance(child.tag, str)].index(node))
            node = parent
        return path

    def test_field_dropped_outside_a_group_gets_a_group(self):
        """A field dropped next to the title (a div, not a group) would be
        shown without label: it is placed after the div, in a new group."""
        model = self.Studio.create_app({"app_name": "Rooms"})["model"]
        name = self.Studio.create_field(model, {"ttype": "integer", "label": "Seats"})
        data, arch = self._arch(model, "form")
        title_field = arch.xpath("//field[@name='x_name']")[0]
        self.Studio.apply_view_operation(model, "form", data["view_id"], {
            "type": "add_field", "field": name, "target": self._path(arch, title_field),
            "position": "after",
        })
        data, arch = self._arch(model, "form")
        field = arch.xpath(f"//field[@name='{name}']")[0]
        self.assertEqual(field.getparent().tag, "group")
        # moving it back next to the title keeps it in a group
        other = self.Studio.create_field(model, {"ttype": "char", "label": "Floor"})
        self.Studio.apply_view_operation(model, "form", data["view_id"], {
            "type": "add_field", "field": other, "target": self._path(arch, field),
            "position": "after",
        })
        data, arch = self._arch(model, "form")
        self.Studio.apply_view_operation(model, "form", data["view_id"], {
            "type": "move", "source": self._path(arch, arch.xpath(f"//field[@name='{other}']")[0]),
            "target": self._path(arch, arch.xpath("//field[@name='x_name']")[0]), "position": "after",
        })
        _data, arch = self._arch(model, "form")
        self.assertEqual(arch.xpath(f"//field[@name='{other}']")[0].getparent().tag, "group")

    def test_two_columns_stay_out_of_a_group_of_fields(self):
        """A group holding a child group is shown as an outer group, whose
        fields lose their label: two columns dropped among fields go in the
        sheet, after the groups."""
        model = self.Studio.create_app({"app_name": "Desks"})["model"]
        data, arch = self._arch(model, "form")
        title_field = arch.xpath("//field[@name='x_name']")[0]
        name = self.Studio.create_field(model, {"ttype": "integer", "label": "Width"})
        self.Studio.apply_view_operation(model, "form", data["view_id"], {
            "type": "add_field", "field": name, "target": self._path(arch, title_field),
            "position": "after",
        })
        data, arch = self._arch(model, "form")
        field = arch.xpath(f"//field[@name='{name}']")[0]
        for position in ("after", "before"):
            self.Studio.apply_view_operation(model, "form", data["view_id"], {
                "type": "add_element", "element": "group",
                "target": self._path(arch, field), "position": position,
            })
            data, arch = self._arch(model, "form")
            field = arch.xpath(f"//field[@name='{name}']")[0]
            self.assertFalse([child for child in field.getparent() if child.tag == "group"])
        # moving the two columns back among the fields keeps them out too
        columns = arch.xpath("//group[starts-with(@name, 'studio_group_')][group]")[0]
        self.Studio.apply_view_operation(model, "form", data["view_id"], {
            "type": "move", "source": self._path(arch, columns),
            "target": self._path(arch, field), "position": "after",
        })
        _data, arch = self._arch(model, "form")
        field = arch.xpath(f"//field[@name='{name}']")[0]
        self.assertFalse([child for child in field.getparent() if child.tag == "group"])
        for columns in arch.xpath("//group[starts-with(@name, 'studio_group_')][group]"):
            self.assertNotEqual(columns.getparent().tag, "group")

    def test_field_dropped_in_the_sheet_goes_in_the_last_group(self):
        model = self.Studio.create_app({"app_name": "Desks"})["model"]
        name = self.Studio.create_field(model, {"ttype": "char", "label": "Color"})
        data, arch = self._arch(model, "form")
        self.Studio.apply_view_operation(model, "form", data["view_id"], {
            "type": "add_field", "field": name, "target": self._path(arch, arch.xpath("//sheet")[0]),
            "position": "inside",
        })
        _data, arch = self._arch(model, "form")
        self.assertEqual(arch.xpath(f"//field[@name='{name}']")[0].getparent().get("name"), "studio_group_right")

    def test_selection_options_are_unique(self):
        with self.assertRaises(UserError):
            self.Studio.create_field("res.partner", {
                "ttype": "selection", "label": "Level", "selection": ["Gold", "gold "],
            })

    def test_selection_usage(self):
        model = self.Studio.create_app({"app_name": "Usage"})["model"]
        name = self.Studio.create_field(model, {
            "ttype": "selection", "label": "State", "selection": ["Planned", "Done"],
        })
        self.env[model].create({"x_name": "A", name: "done"})
        both = [["planned", "Planned"], ["done", "Done"]]
        self.assertEqual(self.Studio.selection_usage(model, name, both), 0)
        self.assertEqual(self.Studio.selection_usage(model, name, [["planned", "Planned"]]), 1)
        # typed again with the same label: the option and its records are kept
        retyped = [["planned", "Planned"], [False, "done "]]
        self.assertEqual(self.Studio.selection_usage(model, name, retyped), 0)
        self.Studio.update_field(model, name, {"selection": retyped})
        self.assertEqual(self.env[model].search([]).mapped(name), ["done"])

    def test_formula_unknown_field(self):
        model = self.Studio.create_app({"app_name": "Books"})["model"]
        with self.assertRaisesRegex(UserError, "x_studio_pagez"):
            self.Studio.create_field(model, {
                "mode": "computed", "ttype": "float", "label": "Hours",
                "expression": "record.x_studio_pagez / 40",
            })
        self.Studio.create_field(model, {
            "mode": "computed", "ttype": "char", "label": "Upper",
            "expression": "(record.x_name or '').upper() + record.create_uid.name",
        })

    def test_formula_syntax_error(self):
        with self.assertRaisesRegex(UserError, "column"):
            self.Studio.create_field("res.partner", {
                "mode": "computed", "ttype": "integer", "label": "Bad", "expression": "record.id >",
            })

    def test_first_group_by_of_a_new_app(self):
        model = self.Studio.create_app({"app_name": "Shows"})["model"]
        name = self.Studio.create_field(model, {
            "ttype": "selection", "label": "State", "selection": ["Planned", "Done"],
        })
        data = self.Studio.get_editor_data(model, "search")
        self.Studio.apply_view_operation(model, "search", data["view_id"], {
            "type": "add_filter", "kind": "groupby", "field": name,
        })
        _data, arch = self._arch(model, "search")
        self.assertTrue(arch.xpath(f"//group/filter[contains(@context, '{name}')]"))

    def test_id_cannot_group(self):
        data = self.Studio.get_editor_data("res.partner", "search")
        self.assertFalse(data["fields"]["id"]["groupable"])

    def test_field_name_is_unique(self):
        first = self.Studio.create_field("res.partner", {"ttype": "integer", "label": "Points"})
        second = self.Studio.create_field("res.partner", {"ttype": "integer", "label": "points!"})
        self.assertNotEqual(first, second)

    def test_selection_field_needs_options(self):
        with self.assertRaises(UserError):
            self.Studio.create_field("res.partner", {"ttype": "selection", "label": "Size", "selection": []})

    def test_computed_field(self):
        name = self.Studio.create_field("res.partner", {
            "mode": "computed", "ttype": "char", "label": "Upper name",
            "expression": "(record.name or '').upper()",
        })
        partner = self.env["res.partner"].create({"name": "abc"})
        self.assertEqual(partner[name], "ABC")

    def test_hide_and_reset_view(self):
        data, arch = self._arch("res.partner", "list")
        path = [0]  # first column
        first = [child for child in arch if isinstance(child.tag, str)][0]
        self.Studio.apply_view_operation("res.partner", "list", data["view_id"], {
            "type": "remove", "target": path,
        })
        _data, arch = self._arch("res.partner", "list")
        first_after = [child for child in arch if isinstance(child.tag, str)][0]
        self.assertEqual(first_after.get("name"), first.get("name"))
        self.assertEqual(first_after.get("column_invisible"), "True")
        result = self.Studio.reset_view("res.partner", "list", data["view_id"])
        self.assertFalse(result["studio_view_id"])

    def test_add_filter_to_search_view(self):
        data, _arch = self._arch("res.partner", "search")
        self.Studio.apply_view_operation("res.partner", "search", data["view_id"], {
            "type": "add_filter", "kind": "filter", "label": "Companies only",
            "domain": "[('is_company', '=', True)]",
        })
        _data, arch = self._arch("res.partner", "search")
        self.assertTrue(arch.xpath("//filter[@string='Companies only']"))

    def test_invalid_operation(self):
        data, _arch = self._arch("res.partner", "form")
        with self.assertRaises(UserError):
            self.Studio.apply_view_operation("res.partner", "form", data["view_id"], {"type": "unlink_all"})

    # applications and menus ---------------------------------------------

    def test_create_app(self):
        result = self.Studio.create_app({"app_name": "Fleet of tools", "model_name": "Tool", "color": "#2E86AB"})
        model = result["model"]
        self.assertTrue(model.startswith("x_"))
        self.assertIn(model, self.env)
        record = self.env[model].create({"x_name": "Hammer"})
        self.assertEqual(record.display_name, "Hammer")
        action = self.env["ir.actions.act_window"].browse(result["action_id"])
        self.assertEqual(action.res_model, model)
        self.assertEqual(action.name, "Tool")
        app = self.env["ir.ui.menu"].browse(result["menu_id"])
        self.assertEqual(app.name, "Fleet of tools")
        self.assertEqual(app.child_id.action, action)
        for view_type in ("form", "list", "search"):
            self.assertTrue(self.env["ir.ui.view"].search_count([("model", "=", model), ("type", "=", view_type)]))

    def test_create_app_record_name_defaults_to_app_name(self):
        result = self.Studio.create_app({"app_name": "Vehicles", "color": "#2E86AB"})
        self.assertEqual(self.env["ir.model"]._get(result["model"]).name, "Vehicles")

    def test_create_app_translates_base_fields(self):
        result = self.Studio.create_app({"app_name": "Rooms", "model_name": "Room", "color": "#2E86AB"})
        Fields = self.env["ir.model.fields"]
        langs = [code for code, _name in self.env["res.lang"].get_installed()]
        for name, source_name in (("x_name", "name"), ("create_date", "create_date"), ("write_uid", "write_uid")):
            field = Fields._get(result["model"], name)
            source = Fields._get("res.partner", source_name)
            self.assertEqual(field.with_context(lang="en_US").field_description,
                             source.with_context(lang="en_US").field_description)
            for lang in langs:
                self.assertEqual(field.with_context(lang=lang).field_description,
                                 source.with_context(lang=lang).field_description)
        form = self.env["ir.ui.view"].search([("model", "=", result["model"]), ("type", "=", "form")])
        self.assertIn('placeholder="Name"', form.with_context(lang="en_US").arch_db)

    def test_create_app_checks_values(self):
        with self.assertRaises(UserError):
            self.Studio.create_app({"app_name": " ", "color": "#2E86AB"})
        with self.assertRaises(UserError):
            self.Studio.create_app({"app_name": "Bad color", "color": "red"})

    def test_menu_rename_renames_its_action(self):
        result = self.Studio.create_app({"app_name": "Library", "model_name": "Book", "color": "#2E86AB"})
        tree = self.Studio.get_menu_tree(result["menu_id"])
        sub = tree["children"][0]
        self.Studio.save_menu_tree(result["menu_id"], [
            {"key": tree["id"], "name": tree["name"], "parent_key": False},
            {"key": sub["id"], "name": "Books", "parent_key": tree["id"], "sequence": 10},
        ])
        self.assertEqual(self.env["ir.actions.act_window"].browse(result["action_id"]).name, "Books")

    def test_menu_rename_keeps_a_shared_action(self):
        result = self.Studio.create_app({"app_name": "Garage", "model_name": "Car", "color": "#2E86AB"})
        tree = self.Studio.get_menu_tree(result["menu_id"])
        sub = tree["children"][0]
        self.env["ir.ui.menu"].create({
            "name": "Car again", "parent_id": result["menu_id"],
            "action": f"ir.actions.act_window,{result['action_id']}",
        })
        self.Studio.save_menu_tree(result["menu_id"], [
            {"key": tree["id"], "name": tree["name"], "parent_key": False},
            {"key": sub["id"], "name": "Cars", "parent_key": tree["id"], "sequence": 10},
        ])
        self.assertEqual(self.env["ir.actions.act_window"].browse(result["action_id"]).name, "Car")

    def test_menu_add_and_delete(self):
        result = self.Studio.create_app({"app_name": "Shop", "model_name": "Item", "color": "#2E86AB"})
        tree = self.Studio.get_menu_tree(result["menu_id"])
        tree = self.Studio.save_menu_tree(result["menu_id"], [
            {"key": tree["id"], "name": tree["name"], "parent_key": False},
            {"key": "new_1", "name": "Contacts", "parent_key": tree["id"], "sequence": 20, "model": "res.partner"},
        ])
        names = [child["name"] for child in tree["children"]]
        self.assertIn("Contacts", names)
        new_menu = next(child for child in tree["children"] if child["name"] == "Contacts")
        tree = self.Studio.save_menu_tree(result["menu_id"], [
            {"key": tree["id"], "name": tree["name"], "parent_key": False},
        ], [new_menu["id"]])
        self.assertFalse(self.env["ir.ui.menu"].browse(new_menu["id"]).exists())

    # security --------------------------------------------------------------

    def test_only_administrators(self):
        user = new_test_user(self.env, login="studio_basic_user", groups="base.group_user")
        Studio = self.Studio.with_user(user)
        with self.assertRaises(AccessError):
            Studio.get_editor_data("res.partner", "form")
        with self.assertRaises(AccessError):
            Studio.create_field("res.partner", {"ttype": "char", "label": "Nope"})
        with self.assertRaises(AccessError):
            Studio.create_app({"app_name": "Nope", "color": "#2E86AB"})
