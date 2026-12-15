"""Server side service of Expodo Studio.

Every customization is stored in standard Odoo records, the same way the
database would hold them if they had been made by hand:

* fields and models are ``ir.model.fields`` / ``ir.model`` records in
  ``manual`` state, prefixed with ``x_``;
* view changes are written in one extension view (``mode=extension``,
  priority 99) per customized primary view;
* every created record gets an external id in the pseudo module
  ``expodo_studio_customization`` so that it can be found (and exported by
  a future add-on) and survives the uninstallation of ``expodo_studio``.

Extension points for add-ons (automations, reports, other view types...):

* ``_studio_view_types()``: view types the editor can customize;
* ``_studio_field_types()``: field types offered in the editor;
* ``_studio_op_<name>(arch, view_type, operation)``: view operations, each
  returns the list of xpath specs to append to the extension view.
"""

import base64
import re
import secrets
import unicodedata

from lxml import etree
from markupsafe import escape

from odoo import api, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.fields import Command

CUSTOM_MODULE = "expodo_studio_customization"
FIELD_TYPES = (
    "char", "text", "integer", "float", "date", "datetime",
    "boolean", "selection", "many2one",
)
VIEW_TYPES = ("form", "list", "search")
EDITABLE_ATTRIBUTES = (
    "string", "help", "placeholder", "required", "readonly",
    "invisible", "column_invisible", "optional", "widget", "domain",
)
ELEMENT_TAGS_WITH_NAME = ("group", "page", "notebook", "separator", "div", "button", "filter")
COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
FIELD_NAME_RE = re.compile(r"^x_[a-z0-9_]+$")
RECORD_PATH_RE = re.compile(r"\brecord\.([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)")
COMPUTED_TYPES = ("char", "text", "integer", "float", "date", "datetime", "boolean")
GROUPABLE_TYPES = ("char", "integer", "float", "date", "datetime", "boolean", "selection", "many2one")
# containers of a form in which blocks (groups, notebooks...) are laid out
FORM_BLOCKS = ("sheet", "page", "form")
# where each layout element may be placed in a form (keeps them out of inline
# containers such as the address block or the title)
# (two columns are a group of groups: they go straight in the sheet or a tab)
LAYOUT_PARENTS = {
    "separator": ("group",) + FORM_BLOCKS,
    "group": FORM_BLOCKS,
    "notebook": FORM_BLOCKS,
}


def slugify(value, max_length=40):
    value = unicodedata.normalize("NFKD", value or "").encode("ascii", "ignore").decode()
    value = re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")
    return value[:max_length].strip("_")


class ExpodoStudio(models.AbstractModel):
    _name = "expodo.studio"
    _description = "Expodo Studio"

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @api.model
    def _check_studio_access(self):
        if not self.env.user.has_group("base.group_system"):
            raise AccessError(self.env._("Only administrators can use Expodo Studio."))

    @api.model
    def _studio_view_types(self):
        return list(VIEW_TYPES)

    @api.model
    def _studio_field_types(self):
        return list(FIELD_TYPES)

    @api.model
    def _check_model(self, model):
        if not model or model not in self.env:
            raise UserError(self.env._("The model %s does not exist.", model))
        if self.env[model]._transient or self.env[model]._abstract:
            raise UserError(self.env._("The model %s cannot be customized.", model))
        return self.env[model]

    @api.model
    def _make_xmlid(self, record, name):
        """Create an external id in the customization pseudo module."""
        IMD = self.env["ir.model.data"].sudo()
        base = slugify(name, 100) or "record"
        xml_name, index = base, 1
        while IMD.search_count([("module", "=", CUSTOM_MODULE), ("name", "=", xml_name)]):
            index += 1
            xml_name = f"{base}_{index}"
        IMD.create({
            "module": CUSTOM_MODULE,
            "name": xml_name,
            "model": record._name,
            "res_id": record.id,
            "noupdate": True,
        })
        return f"{CUSTOM_MODULE}.{xml_name}"

    @api.model
    def _is_custom_record(self, record):
        return bool(self.env["ir.model.data"].sudo().search_count([
            ("module", "=", CUSTOM_MODULE),
            ("model", "=", record._name),
            ("res_id", "=", record.id),
        ]))

    @api.model
    def _unique_name(self, prefix, label, exists):
        base = slugify(label) or "field"
        name = f"{prefix}{base}"
        index = 1
        while exists(name):
            index += 1
            name = f"{prefix}{base}_{index}"
        return name

    # ------------------------------------------------------------------
    # Views
    # ------------------------------------------------------------------

    @api.model
    def _get_root_view(self, model, view_type, view_id=False):
        View = self.env["ir.ui.view"].sudo()
        view = View.browse(int(view_id)).exists() if view_id else View
        if view and (view.model != model or view.type != view_type or view.mode != "primary"):
            view = View
        if not view:
            view = View.browse(View.default_view(model, view_type))
        if not view:
            # The model has no view of this type yet: store the default one
            arch = getattr(self.env[model], f"_get_default_{view_type}_view")()
            view = View.create({
                "name": f"{model}.{view_type}.studio",
                "model": model,
                "type": view_type,
                "mode": "primary",
                "arch": etree.tostring(arch, encoding="unicode"),
            })
            self._make_xmlid(view, f"{model}_{view_type}_view")
        return view

    @api.model
    def _get_studio_view(self, root, create=True):
        View = self.env["ir.ui.view"].sudo()
        ids = self.env["ir.model.data"].sudo().search([
            ("module", "=", CUSTOM_MODULE),
            ("model", "=", "ir.ui.view"),
        ]).mapped("res_id")
        studio = View.search([
            ("id", "in", ids),
            ("inherit_id", "=", root.id),
            ("mode", "=", "extension"),
        ], limit=1)
        if not studio and create:
            studio = View.create({
                "name": f"Expodo Studio: {root.name}",
                "model": root.model,
                "type": root.type,
                "inherit_id": root.id,
                "mode": "extension",
                "priority": 99,
                "arch": "<data/>",
            })
            self._make_xmlid(studio, f"{root.model}_{root.type}_{root.id}_studio_view")
        return studio

    @api.model
    def _fields_info(self, model):
        Model = self.env[model]
        info = Model.fields_get(attributes=[
            "string", "type", "relation", "selection", "required",
            "readonly", "help", "store",
        ])
        manual = set(self.env["ir.model.fields"].sudo().search([
            ("model", "=", model), ("state", "=", "manual"),
        ]).mapped("name"))
        defs = {
            field.name: field for field in self.env["ir.model.fields"].sudo().search([
                ("model", "=", model), ("state", "=", "manual"),
            ])
        }
        for name, desc in info.items():
            desc["name"] = name
            desc["custom"] = name in manual
            field = Model._fields.get(name)
            desc["related"] = field.related if field and field.related else False
            desc["computed"] = bool(field and field.compute and not field.related)
            definition = defs.get(name)
            if definition and definition.compute:
                match = re.search(r"record\[[^\]]+\] = (.*)", definition.compute)
                desc["expression"] = match.group(1).strip() if match else definition.compute
                desc["depends"] = definition.depends or ""
            desc["groupable"] = bool(
                field and field.store and field.type in GROUPABLE_TYPES and name != "id"
            )
        return info

    @api.model
    def get_editor_data(self, model, view_type="form", view_id=False):
        """Everything the client editor needs to display a view."""
        self._check_studio_access()
        Model = self._check_model(model)
        if view_type not in self._studio_view_types():
            raise UserError(self.env._("This view type cannot be edited."))
        root = self._get_root_view(model, view_type, view_id)
        studio = self._get_studio_view(root, create=False)
        ir_model = self.env["ir.model"]._get(model)
        return {
            "model": model,
            "model_name": ir_model.name,
            "model_custom": ir_model.state == "manual",
            "view_type": view_type,
            "view_id": root.id,
            "view_name": root.name,
            "studio_view_id": studio.id if studio else False,
            "arch": root.get_combined_arch(),
            "fields": self._fields_info(model),
            "view_types": self._studio_view_types(),
            "field_types": self._studio_field_types(),
            "record_name": Model._description,
        }

    @api.model
    def _resolve_path(self, arch, path):
        node = arch
        for index in path or []:
            children = [child for child in node if isinstance(child.tag, str)]
            if not isinstance(index, int) or index < 0 or index >= len(children):
                raise UserError(self.env._("The view has changed, please reload the editor."))
            node = children[index]
        return node

    @api.model
    def _node_xpath(self, arch, node):
        """Most robust xpath expression locating ``node`` in ``arch``."""
        name = node.get("name")
        expr = None
        if node.tag == "field" and name:
            expr = f"//field[@name='{name}'][not(ancestor::field)]"
        elif node.tag in ELEMENT_TAGS_WITH_NAME and name and "'" not in name:
            expr = f"//{node.tag}[@name='{name}']"
        if expr:
            found = arch.xpath(expr)
            if len(found) == 1 and found[0] is node:
                return expr
        if node is arch:
            return f"/{arch.tag}"
        parts = []
        current = node
        while current is not arch:
            parent = current.getparent()
            same = [child for child in parent if child.tag == current.tag]
            parts.append(f"{current.tag}[{same.index(current) + 1}]")
            current = parent
        return f"/{arch.tag}/" + "/".join(reversed(parts))

    @staticmethod
    def _xpath(expr, position):
        return etree.Element("xpath", expr=expr, position=position)

    @api.model
    def _check_position(self, position, target):
        if position not in ("before", "after", "inside"):
            raise UserError(self.env._("Invalid position."))
        if position == "inside" and target.tag == "field":
            raise UserError(self.env._("An element cannot be placed inside a field."))

    @api.model
    def _form_anchor(self, target, position, parents):
        """Climb from ``target`` until the element would be placed in one of
        the ``parents`` tags. Returns ``(target, position)``, or ``(None,
        None)`` when no such parent exists."""
        if position == "inside" and target.tag in parents:
            return target, position
        node = target
        if position == "inside":
            position = "after"
        while node.getparent() is not None and node.getparent().tag not in parents:
            node = node.getparent()
            position = "after"
        if node.getparent() is None:
            return None, None
        return node, position

    @api.model
    def _outside_field_group(self, target, position):
        """Keep a new two-column group out of a group that holds fields.

        Odoo shows a group with a child group as an outer group, whose
        fields lose their label: the new group goes after such a group."""
        def holds_fields(group):
            return group.tag == "group" and any(
                isinstance(child.tag, str) and child.tag != "group" for child in group
            )
        parent = target if position == "inside" else target.getparent()
        while parent is not None and holds_fields(parent):
            target, position = parent, "after"
            parent = target.getparent()
        return target, position

    @api.model
    def _form_field_anchor(self, target, position):
        """Where a field dropped in a form really goes.

        A field only gets its label inside a ``group``: a field dropped in an
        inline container (the address block, a title...) or directly in a
        sheet or a tab would be shown without label. Returns ``(target,
        position, wrap)``, ``wrap`` meaning that the field must be put in a
        new group."""
        if position == "inside" and target.tag in FORM_BLOCKS:
            groups = [child for child in target if child.tag == "group"]
            last = [child for child in target if isinstance(child.tag, str)]
            if groups and last and last[-1] is groups[-1]:
                inner = [child for child in groups[-1] if child.tag == "group"]
                return (inner[-1] if inner else groups[-1]), "inside", False
            return target, position, True
        anchor, position = self._form_anchor(target, position, ("group",) + FORM_BLOCKS)
        if anchor is None:
            raise UserError(self.env._("A field cannot be placed here."))
        return anchor, position, anchor.getparent().tag != "group"

    @api.model
    def _studio_op_add_field(self, arch, view_type, operation):
        field_name = operation.get("field")
        if field_name not in self.env[self.env.context["expodo_studio_model"]]._fields:
            raise UserError(self.env._("The field %s does not exist.", field_name))
        target = self._resolve_path(arch, operation.get("target"))
        position = operation.get("position", "after")
        self._check_position(position, target)
        wrap = False
        if view_type == "form":
            target, position, wrap = self._form_field_anchor(target, position)
        spec = self._xpath(self._node_xpath(arch, target), position)
        parent = spec
        if wrap:
            parent = etree.SubElement(spec, "group", name=f"studio_group_{secrets.token_hex(3)}")
        node = etree.SubElement(parent, "field", name=field_name)
        if view_type == "list" and operation.get("optional"):
            node.set("optional", "show")
        return [spec]

    @api.model
    def _studio_op_add_element(self, arch, view_type, operation):
        if view_type != "form":
            raise UserError(self.env._("Layout elements are only available in forms."))
        element = operation.get("element")
        target = self._resolve_path(arch, operation.get("target"))
        position = operation.get("position", "after")
        self._check_position(position, target)
        # keep layout elements out of inline containers (address block, title...)
        parents = LAYOUT_PARENTS.get(element)
        if parents:
            target, position = self._form_anchor(target, position, parents)
            if target is None:
                raise UserError(self.env._("This element cannot be placed here."))
        uid = secrets.token_hex(3)
        label = operation.get("label") or ""
        if element == "separator":
            node = etree.Element("separator", name=f"studio_separator_{uid}",
                                 string=label or self.env._("New section"))
        elif element == "group":
            node = etree.Element("group", name=f"studio_group_{uid}")
            if label:
                node.set("string", label)
            etree.SubElement(node, "group", name=f"studio_group_{uid}_left")
            etree.SubElement(node, "group", name=f"studio_group_{uid}_right")
        elif element == "page":
            if target.tag == "notebook":
                position = "inside"
            elif target.tag != "page":
                raise UserError(self.env._("A tab must be added in a notebook."))
            node = etree.Element("page", name=f"studio_page_{uid}",
                                 string=label or self.env._("New tab"))
            etree.SubElement(node, "group", name=f"studio_group_{uid}")
        elif element == "notebook":
            node = etree.Element("notebook", name=f"studio_notebook_{uid}")
            page = etree.SubElement(node, "page", name=f"studio_page_{uid}",
                                    string=label or self.env._("New tab"))
            etree.SubElement(page, "group", name=f"studio_group_{uid}")
        else:
            raise UserError(self.env._("Unknown element."))
        spec = self._xpath(self._node_xpath(arch, target), position)
        spec.append(node)
        return [spec]

    @api.model
    def _search_default_target(self, arch, groupby):
        """Where to append a new filter when no position is given."""
        filters = [
            node for node in arch.iter("filter")
            if bool("group_by" in (node.get("context") or "")) == groupby
        ]
        if filters:
            return filters[-1], "after"
        if groupby:
            return arch, "inside"
        fields_ = [node for node in arch if node.tag == "field"]
        if fields_:
            return fields_[-1], "after"
        return arch, "inside"

    @api.model
    def _studio_op_add_filter(self, arch, view_type, operation):
        """Add a filter or a group by to a search view."""
        if view_type != "search":
            raise UserError(self.env._("Filters can only be added to a search view."))
        Model = self.env[self.env.context["expodo_studio_model"]]
        groupby = operation.get("kind") == "groupby"
        uid = secrets.token_hex(3)
        label = (operation.get("label") or "").strip()
        if groupby:
            field_name = operation.get("field")
            field = Model._fields.get(field_name)
            if not field or field.type not in GROUPABLE_TYPES or not field.store or field_name == "id":
                raise UserError(self.env._("This field cannot be used to group records."))
            node = etree.Element(
                "filter", name=f"studio_groupby_{uid}",
                string=label or field.get_description(self.env)["string"],
                context=repr({"group_by": field_name}),
            )
        else:
            if not label:
                raise UserError(self.env._("The filter label is required."))
            domain = operation.get("domain") or "[]"
            node = etree.Element("filter", name=f"studio_filter_{uid}", string=label, domain=domain)
        if operation.get("target") is not None:
            target = self._resolve_path(arch, operation["target"])
            position = operation.get("position", "after")
            self._check_position(position, target)
        else:
            target, position = self._search_default_target(arch, groupby)
        if groupby and target is arch:
            # only a name: Odoo 19 search views refuse "expand" and "string"
            group = etree.Element("group", name=f"studio_groupby_group_{uid}")
            group.append(node)
            node = group
        elif not groupby and target is arch and len(arch):
            sep = etree.Element("separator")
            spec = self._xpath(self._node_xpath(arch, target), position)
            spec.extend([sep, node])
            return [spec]
        spec = self._xpath(self._node_xpath(arch, target), position)
        spec.append(node)
        return [spec]

    @api.model
    def _studio_op_move(self, arch, view_type, operation):
        source = self._resolve_path(arch, operation.get("source"))
        target = self._resolve_path(arch, operation.get("target"))
        position = operation.get("position", "after")
        self._check_position(position, target)
        if source is target or source in target.iterancestors():
            return []
        if source is arch:
            raise UserError(self.env._("The root of the view cannot be moved."))
        wrap = False
        same_container = (
            position != "inside" and target.getparent() is source.getparent()
        )
        if view_type == "form" and source.tag == "field" and not same_container:
            target, position, wrap = self._form_field_anchor(target, position)
            if source is target or source in target.iterancestors():
                return []
        parents = LAYOUT_PARENTS.get(source.tag) if view_type == "form" else None
        if source.tag == "group" and not source.xpath("./group"):
            parents = ("group",) + FORM_BLOCKS
        if parents:
            target, position = self._form_anchor(target, position, parents)
            if target is None:
                raise UserError(self.env._("This element cannot be placed here."))
            if source.tag == "group":
                target, position = self._outside_field_group(target, position)
            if source is target or source in target.iterancestors():
                return []
        source_expr = self._node_xpath(arch, source)
        spec = self._xpath(self._node_xpath(arch, target), position)
        if not wrap:
            spec.append(self._xpath(source_expr, "move"))
            return [spec]
        # a "move" must be a direct child of its spec: create the group, then
        # move the field inside it
        group_name = f"studio_group_{secrets.token_hex(3)}"
        etree.SubElement(spec, "group", name=group_name)
        fill = self._xpath(f"//group[@name='{group_name}']", "inside")
        fill.append(self._xpath(source_expr, "move"))
        return [spec, fill]

    @api.model
    def _studio_op_attributes(self, arch, view_type, operation):
        target = self._resolve_path(arch, operation.get("target"))
        attrs = operation.get("attrs") or {}
        spec = self._xpath(self._node_xpath(arch, target), "attributes")
        for key, value in attrs.items():
            if key not in EDITABLE_ATTRIBUTES:
                raise UserError(self.env._("The attribute %s cannot be edited.", key))
            attribute = etree.SubElement(spec, "attribute", name=key)
            attribute.text = str(value) if value not in (None, False) else ""
        return [spec] if len(spec) else []

    @api.model
    def _studio_op_remove(self, arch, view_type, operation):
        """Hide an element: safer than deleting it (other views or
        modifiers may depend on it) and can be undone."""
        attr = "column_invisible" if view_type == "list" else "invisible"
        return self._studio_op_attributes(arch, view_type, {
            "target": operation.get("target"),
            "attrs": {attr: "True"},
        })

    @api.model
    def apply_view_operation(self, model, view_type, view_id, operation):
        """Apply one editor operation and return the refreshed editor data."""
        self._check_studio_access()
        self._check_model(model)
        if view_type not in self._studio_view_types():
            raise UserError(self.env._("This view type cannot be edited."))
        op_name = (operation or {}).get("type", "")
        method = getattr(self, f"_studio_op_{op_name}", None)
        if not re.match(r"^[a-z_]+$", op_name) or method is None:
            raise UserError(self.env._("Unknown operation %s.", op_name))
        root = self._get_root_view(model, view_type, view_id)
        arch = root._get_combined_arch()
        specs = method.__func__(self.with_context(expodo_studio_model=model), arch, view_type, operation)
        if specs:
            studio = self._get_studio_view(root).with_context(lang="en_US")
            studio_arch = etree.fromstring(studio.arch)
            for spec in specs:
                studio_arch.append(spec)
            try:
                studio.write({"arch": etree.tostring(studio_arch, encoding="unicode")})
            except ValidationError as error:
                raise UserError(self.env._(
                    "This change would make the view invalid:\n%s", error.args[0],
                )) from error
        return self.get_editor_data(model, view_type, root.id)

    @api.model
    def reset_view(self, model, view_type, view_id):
        """Remove every customization made on a view."""
        self._check_studio_access()
        root = self._get_root_view(model, view_type, view_id)
        studio = self._get_studio_view(root, create=False)
        if studio:
            studio.unlink()
        return self.get_editor_data(model, view_type, root.id)

    # ------------------------------------------------------------------
    # Fields
    # ------------------------------------------------------------------

    @api.model
    def _resolve_selection_options(self, options, existing):
        """Normalize ``options`` (labels or [value, label] pairs) into
        (value, label) pairs. An option typed again with the label of an
        existing one gets its value back, so the records keep it."""
        pairs = []
        for option in options or []:
            if isinstance(option, (list, tuple)):
                value, label = option[0], option[1]
            else:
                value, label = None, option
            pairs.append((value or None, (label or "").strip()))
        known = {sel.value for sel in existing}
        taken = {value for value, _label in pairs if value in known}
        by_label = {}
        for sel in existing:
            if sel.value not in taken:
                by_label.setdefault((sel.name or "").strip().lower(), sel.value)
        resolved = []
        for value, label in pairs:
            if label and value not in known:
                value = by_label.pop(label.lower(), None)
            resolved.append((value, label))
        return resolved

    @api.model
    def _selection_commands(self, options, existing=None):
        """``options``: list of labels or of [value, label] pairs."""
        existing = existing or self.env["ir.model.fields.selection"]
        by_value = {sel.value: sel for sel in existing}
        commands, kept, used = [], set(), set(existing.mapped("value"))
        options = self._resolve_selection_options(options, existing)
        labels = [label.lower() for _value, label in options if label]
        if len(labels) != len(set(labels)):
            raise UserError(self.env._("Two options of a selection field cannot have the same label."))
        for sequence, (value, label) in enumerate(options):
            if not label:
                continue
            if value and value in by_value:
                by_value[value].write({"name": label, "sequence": sequence})
                kept.add(value)
                continue
            value = slugify(label) or f"option_{sequence + 1}"
            base, index = value, 1
            while value in used:
                index += 1
                value = f"{base}_{index}"
            used.add(value)
            commands.append(Command.create({"value": value, "name": label, "sequence": sequence}))
        commands += [Command.delete(sel.id) for sel in existing if sel.value not in kept]
        if not kept and not any(command[0] == Command.CREATE for command in commands):
            raise UserError(self.env._("A selection field needs at least one option."))
        return commands

    @api.model
    def create_field(self, model, values):
        """Create a custom field, return its technical name."""
        self._check_studio_access()
        self._check_model(model)
        mode = values.get("mode") or "simple"
        ttype = values.get("ttype") if mode != "related" else "char"
        if ttype not in self._studio_field_types():
            raise UserError(self.env._("This field type is not supported."))
        label = (values.get("label") or "").strip()
        if not label:
            raise UserError(self.env._("The field label is required."))
        Fields = self.env["ir.model.fields"].sudo()
        Model = self.env[model]
        name = (values.get("name") or "").strip()
        if name:
            if not FIELD_NAME_RE.match(name):
                raise UserError(self.env._(
                    "The technical name must start with x_ and contain only "
                    "lowercase letters, digits and underscores."))
            if name in Model._fields:
                raise UserError(self.env._("The field %s already exists.", name))
        else:
            name = self._unique_name("x_studio_", label, lambda n: n in Model._fields)
        vals = {
            "model_id": self.env["ir.model"]._get(model).id,
            "name": name,
            "field_description": label,
            "ttype": ttype,
            "state": "manual",
            "help": values.get("help") or False,
            "required": bool(values.get("required")) and mode == "simple",
            "copied": mode == "simple",
        }
        if mode == "related":
            vals.update(self._related_field_vals(Model, values.get("related")))
            vals["store"] = bool(values.get("store"))
        elif mode == "computed":
            if ttype not in COMPUTED_TYPES:
                raise UserError(self.env._("This field type cannot be computed."))
            vals.update(self._computed_field_vals(Model, name, values))
        elif ttype == "selection":
            vals["selection_ids"] = self._selection_commands(values.get("selection"))
        elif ttype == "many2one":
            relation = values.get("relation")
            if not relation or relation not in self.env or self.env[relation]._transient \
                    or self.env[relation]._abstract:
                raise UserError(self.env._("Please choose a valid related model."))
            vals.update(relation=relation, on_delete="set null")
        field = Fields.create(vals)
        self._make_xmlid(field, f"{model}_{name}")
        if mode == "computed":
            self._check_computed_field(model, name)
        return name

    @api.model
    def _related_field_vals(self, Model, path):
        """Values of a related field following ``path`` from ``Model``."""
        names = (path or "").strip().split(".")
        if not path or len(names) < 2:
            raise UserError(self.env._("Choose a field reached through a relation, for example partner_id.email."))
        current = Model
        field = None
        for index, fname in enumerate(names):
            field = current._fields.get(fname)
            if field is None:
                raise UserError(self.env._("Unknown field %(field)s in %(path)s.", field=fname, path=path))
            if index < len(names) - 1:
                if not field.relational:
                    raise UserError(self.env._(
                        "The field %(field)s of %(path)s is not a relation.", field=fname, path=path))
                current = self.env[field.comodel_name]
        if field.type not in FIELD_TYPES:
            raise UserError(self.env._("Related fields of this type are not supported."))
        vals = {
            "related": ".".join(names),
            "ttype": field.type,
            "readonly": True,
            "copied": False,
            "required": False,
        }
        if field.type == "many2one":
            vals["relation"] = field.comodel_name
        if field.type == "selection":
            selection = field._description_selection(self.env)
            vals["selection_ids"] = [
                Command.create({"value": value, "name": label, "sequence": seq})
                for seq, (value, label) in enumerate(selection)
            ]
        return vals

    @api.model
    def _computed_dependencies(self, Model, expression):
        deps = []
        for match in RECORD_PATH_RE.finditer(expression):
            current, kept = Model, []
            for fname in match.group(1).split("."):
                field = current._fields.get(fname)
                if field is None or fname == "id":
                    break
                kept.append(fname)
                if not field.relational:
                    break
                current = self.env[field.comodel_name]
            dep = ".".join(kept)
            if dep and dep not in deps:
                deps.append(dep)
        return deps

    @api.model
    def _check_formula_fields(self, Model, expression):
        """Report a misspelt field now: a model without records would
        otherwise accept the formula and fail on the first record."""
        for match in RECORD_PATH_RE.finditer(expression):
            current = Model
            for fname in match.group(1).split("."):
                field = current._fields.get(fname)
                if field is None:
                    if not hasattr(type(current), fname):
                        raise UserError(self.env._(
                            "The formula uses a field that does not exist: %s", match.group(0),
                        ))
                    break
                if not field.relational:
                    break
                current = self.env[field.comodel_name]

    @api.model
    def _computed_field_vals(self, Model, name, values):
        expression = (values.get("expression") or "").strip()
        if not expression:
            raise UserError(self.env._("The formula of a computed field is required."))
        if "\n" in expression:
            raise UserError(self.env._("The formula must fit on one line."))
        try:
            compile(expression, "formula", "eval")
        except SyntaxError as error:
            raise UserError(self.env._(
                "The formula is not valid: %(error)s (column %(column)s).",
                error=error.msg, column=error.offset or 1,
            )) from error
        self._check_formula_fields(Model, expression)
        depends = (values.get("depends") or "").strip()
        if not depends:
            depends = ",".join(self._computed_dependencies(Model, expression))
        return {
            "compute": f"for record in self:\n    record[{name!r}] = {expression}\n",
            "depends": depends or False,
            "store": bool(values.get("store")),
            "readonly": True,
            "copied": False,
            "required": False,
        }

    @api.model
    def _check_computed_field(self, model, name):
        """Evaluate the formula on a few records to report errors now."""
        records = self.env[model].search([], limit=5)
        try:
            records.invalidate_recordset([name])
            records.mapped(name)
        except Exception as error:  # noqa: BLE001 the formula is user input
            raise UserError(self.env._("The formula cannot be computed:\n%s", error)) from error

    @api.model
    def update_field(self, model, name, values):
        """Edit the definition of a custom field."""
        self._check_studio_access()
        field = self.env["ir.model.fields"].sudo().search([
            ("model", "=", model), ("name", "=", name),
        ], limit=1)
        if not field or field.state != "manual":
            raise UserError(self.env._("Only custom fields can be edited here."))
        vals = {}
        if "label" in values:
            label = (values["label"] or "").strip()
            if not label:
                raise UserError(self.env._("The field label is required."))
            vals["field_description"] = label
        if "help" in values:
            vals["help"] = values["help"] or False
        if "required" in values:
            vals["required"] = bool(values["required"])
        if "expression" in values and field.compute:
            vals.update(self._computed_field_vals(self.env[model], name, {
                "expression": values["expression"],
                "depends": values.get("depends"),
                "store": field.store,
            }))
            vals.pop("store")
        if "selection" in values and field.ttype == "selection" and not field.related:
            vals["selection_ids"] = self._selection_commands(values["selection"], field.selection_ids)
        if vals:
            field.write(vals)
            if field.compute:
                self._check_computed_field(model, name)
        return self._fields_info(model).get(name)

    @api.model
    def selection_usage(self, model, name, options):
        """Number of records that use an option the new ``options`` remove."""
        self._check_studio_access()
        field = self.env["ir.model.fields"].sudo().search([
            ("model", "=", model), ("name", "=", name), ("ttype", "=", "selection"),
        ], limit=1)
        if not field or not field.store or field.related:
            return 0
        kept = {
            value for value, label in self._resolve_selection_options(options, field.selection_ids)
            if value and label
        }
        removed = [value for value in field.selection_ids.mapped("value") if value not in kept]
        if not removed:
            return 0
        return self.env[model].sudo().with_context(active_test=False).search_count([(name, "in", removed)])

    @api.model
    def get_models(self):
        """Models that can be targeted by a many2one or a menu."""
        self._check_studio_access()
        models_ = self.env["ir.model"].sudo().search([("transient", "=", False)], order="name")
        return [
            {"model": m.model, "name": m.name}
            for m in models_ if m.model in self.env and not self.env[m.model]._abstract
        ]

    # ------------------------------------------------------------------
    # Menus
    # ------------------------------------------------------------------

    @api.model
    def _menu_env(self):
        return self.env["ir.ui.menu"].sudo().with_context(**{"ir.ui.menu.full_list": True})

    @api.model
    def get_menu_tree(self, app_id):
        self._check_studio_access()
        Menu = self._menu_env()
        app = Menu.browse(int(app_id)).exists()
        if not app:
            raise UserError(self.env._("This application does not exist."))
        while app.parent_id:
            app = app.parent_id

        def build(menu):
            return {
                "id": menu.id,
                "name": menu.name,
                "sequence": menu.sequence,
                "action": menu.action.name if menu.action else "",
                "custom": self._is_custom_record(menu),
                "children": [build(child) for child in menu.child_id.sorted(lambda m: (m.sequence, m.id))],
            }
        return build(app)

    @api.model
    def _create_window_action(self, model, name):
        action = self.env["ir.actions.act_window"].sudo().create({
            "name": name,
            "res_model": model,
            "view_mode": "list,form",
        })
        self._make_xmlid(action, f"{model}_action")
        return action

    @api.model
    def _rename_menu_action(self, menu, name):
        """Keep the breadcrumb in line with a renamed menu: rename its
        window action, unless another menu opens the same action."""
        action = menu.action
        if not action or action._name != "ir.actions.act_window":
            return
        others = self._menu_env().search_count([
            ("action", "=", f"ir.actions.act_window,{action.id}"),
            ("id", "!=", menu.id),
        ])
        if not others and action.name != name:
            action.sudo().write({"name": name})

    @api.model
    def save_menu_tree(self, app_id, items, deleted_ids=None):
        """Save the edited menu tree of an application.

        ``items``: flat list of ``{key, name, parent_key, sequence, model}``
        where ``key`` is a menu id, or a string for new menus.
        """
        self._check_studio_access()
        Menu = self._menu_env()
        app = Menu.browse(int(app_id)).exists()
        if not app or app.parent_id:
            raise UserError(self.env._("This application does not exist."))
        allowed = Menu.search([("id", "child_of", app.id)])
        allowed_ids = set(allowed.ids)
        keys = {}
        pending = list(items or [])
        # existing menus first, then new menus once their parent exists
        for item in [i for i in pending if isinstance(i.get("key"), int)]:
            if item["key"] not in allowed_ids:
                raise AccessError(self.env._("This menu does not belong to the application."))
            keys[item["key"]] = Menu.browse(item["key"])
        new_items = [i for i in pending if not isinstance(i.get("key"), int)]
        while new_items:
            progress = False
            for item in list(new_items):
                parent_key = item.get("parent_key") or app.id
                if parent_key not in keys and parent_key != app.id:
                    continue
                name = (item.get("name") or "").strip() or self.env._("New menu")
                vals = {"name": name, "parent_id": keys[parent_key].id if parent_key in keys else app.id,
                        "sequence": item.get("sequence", 10)}
                if item.get("model"):
                    self._check_model(item["model"])
                    action = self._create_window_action(item["model"], name)
                    vals["action"] = f"ir.actions.act_window,{action.id}"
                menu = Menu.create(vals)
                self._make_xmlid(menu, f"menu_{name}")
                keys[item["key"]] = menu
                new_items.remove(item)
                progress = True
            if not progress:
                raise UserError(self.env._("Invalid menu tree."))
        for item in pending:
            menu = keys[item["key"]]
            vals = {}
            name = (item.get("name") or "").strip()
            if name and name != menu.name:
                vals["name"] = name
            if menu != app:
                parent_key = item.get("parent_key") or app.id
                parent = keys.get(parent_key) or app
                if parent.id not in allowed_ids and parent not in keys.values():
                    raise AccessError(self.env._("This menu does not belong to the application."))
                if parent != menu.parent_id:
                    vals["parent_id"] = parent.id
                if item.get("sequence") is not None and item["sequence"] != menu.sequence:
                    vals["sequence"] = item["sequence"]
            if vals:
                menu.write(vals)
                if "name" in vals:
                    self._rename_menu_action(menu, vals["name"])
        for menu_id in deleted_ids or []:
            menu = Menu.browse(int(menu_id)).exists()
            if not menu or menu.id not in allowed_ids or menu == app:
                continue
            if self._is_custom_record(menu):
                menu.unlink()
            else:
                menu.active = False
        return self.get_menu_tree(app.id)

    # ------------------------------------------------------------------
    # New application
    # ------------------------------------------------------------------

    @api.model
    def _app_icon(self, name, color):
        letter = escape((name.strip()[:1] or "A").upper())
        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100" viewBox="0 0 100 100">'
            f'<rect width="100" height="100" rx="22" fill="{color}"/>'
            '<text x="50" y="67" font-family="Arial, Helvetica, sans-serif" font-size="50" '
            f'font-weight="bold" fill="#ffffff" text-anchor="middle">{letter}</text></svg>'
        )
        return base64.b64encode(svg.encode()).decode()

    @api.model
    def _translate_base_fields(self, ir_model):
        """Give the fields of a new model (x_name and the automatic fields
        id, create_uid...) the labels and translations of the same fields
        of res.partner, instead of the English label only."""
        Fields = self.env["ir.model.fields"].sudo()
        sources = {"x_name": "name"}
        for field in ir_model.field_id:
            source_name = sources.get(field.name, field.name)
            source = Fields.search([("model", "=", "res.partner"), ("name", "=", source_name)], limit=1)
            if not source:
                continue
            translations = {
                lang: source.with_context(lang=lang).field_description
                for lang, _name in self.env["res.lang"].get_installed()
            }
            translations["en_US"] = source.with_context(lang="en_US").field_description
            field.update_field_translations("field_description", translations)
        self.env.transaction.invalidate_ormcache()

    @api.model
    def create_app(self, values):
        """Create a simple application: model, views, action and menus."""
        self._check_studio_access()
        app_name = (values.get("app_name") or "").strip()
        model_label = (values.get("model_name") or "").strip() or app_name
        if not app_name:
            raise UserError(self.env._("The application name is required."))
        color = values.get("color") or "#2E86AB"
        if not COLOR_RE.match(color):
            raise UserError(self.env._("Invalid color."))
        IrModel = self.env["ir.model"].sudo()
        model = self._unique_name(
            "x_", model_label,
            lambda n: n in self.env or bool(IrModel.search_count([("model", "=", n)])),
        )
        ir_model = IrModel.create({
            "name": model_label,
            "model": model,
            "state": "manual",
            "field_id": [Command.create({
                "name": "x_name",
                "field_description": self.env._("Name"),
                "ttype": "char",
                "required": True,
                "copied": True,
            })],
        })
        self._make_xmlid(ir_model, f"model_{model}")
        self._translate_base_fields(ir_model)
        self._make_xmlid(ir_model.field_id.filtered(lambda f: f.name == "x_name"), f"field_{model}_x_name")
        for group_xmlid, suffix in (("base.group_user", "user"), ("base.group_system", "system")):
            # Odoo 20 replaced ir.model.access and ir.rule by ir.access
            access = self.env["ir.access"].sudo().create({
                "name": f"access_{model}_{suffix}",
                "model_id": ir_model.id,
                "group_id": self.env.ref(group_xmlid).id,
                "operation": "crud",
            })
            self._make_xmlid(access, f"access_{model}_{suffix}")
        # views are written in English, their translations are added below
        View = self.env["ir.ui.view"].sudo().with_context(lang="en_US")
        archs = {
            "form": (
                '<form><sheet>'
                '<div class="oe_title"><h1><field name="x_name" placeholder="Name"/></h1></div>'
                '<group name="studio_main_group">'
                '<group name="studio_group_left"/><group name="studio_group_right"/>'
                '</group></sheet></form>'
            ),
            "list": '<list><field name="x_name"/></list>',
            "search": '<search><field name="x_name"/></search>',
        }
        for view_type, arch in archs.items():
            view = View.create({
                "name": f"{model}.{view_type}",
                "model": model,
                "type": view_type,
                "arch": arch,
            })
            self._make_xmlid(view, f"{model}_{view_type}_view")
            if view_type == "form":
                view.update_field_translations("arch_db", {
                    lang: {"Name": self.with_context(lang=lang).env._("Name")}
                    for lang, _name in self.env["res.lang"].get_installed()
                    if lang != "en_US"
                })
        action = self._create_window_action(model, model_label)
        Menu = self._menu_env()
        app_menu = Menu.create({
            "name": app_name,
            "sequence": 100,
            "web_icon_data": self._app_icon(app_name, color),
        })
        self._make_xmlid(app_menu, f"menu_{model}_root")
        sub_menu = Menu.create({
            "name": model_label,
            "parent_id": app_menu.id,
            "sequence": 10,
            "action": f"ir.actions.act_window,{action.id}",
        })
        self._make_xmlid(sub_menu, f"menu_{model}")
        return {"model": model, "action_id": action.id, "menu_id": app_menu.id}
