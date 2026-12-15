import { Component, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";

import { isExpression, isTrue } from "../core/arch";
import { viewEditorRegistry } from "../core/registries";

const X2MANY = ["one2many", "many2many"];
const DRAGGABLE_TAGS = ["field", "separator", "group", "notebook"];

/** Shared helpers of the form and list canvases. */
export class BaseCanvas extends Component {
    static props = { editor: Object };

    setup() {
        // A view of the editor whose state is observed by this component, so
        // that it renders again when the editor state changes.
        this._editor = Object.create(this.props.editor);
        this._editor.state = useState(this.props.editor.state);
    }

    get editor() {
        return this._editor;
    }

    get root() {
        return this.editor.state.tree;
    }

    hiddenAttr() {
        return "invisible";
    }

    isHidden(node) {
        // conditionally invisible containers (alerts, boxes...) are hidden
        // too: without a record their condition cannot be evaluated. Fields
        // stay visible with a condition badge.
        const value = node.attrs[this.hiddenAttr()];
        if (isTrue(value)) {
            return true;
        }
        return !!value && isExpression(value) && !["field", "page"].includes(node.tag);
    }

    visible(node) {
        return !this.isHidden(node) || this.editor.state.showInvisible;
    }

    fieldInfo(node) {
        return this.editor.fields[node.attrs.name] || {};
    }

    label(node) {
        return this.editor.fieldLabel(node);
    }

    isRequired(node) {
        const value = node.attrs.required;
        return value ? !["0", "false", "False"].includes(value) : !!this.fieldInfo(node).required;
    }

    isReadonly(node) {
        return isTrue(node.attrs.readonly);
    }

    hasCondition(node) {
        return ["invisible", "required", "readonly", "column_invisible"].some(
            (attr) => node.attrs[attr] && isExpression(node.attrs[attr])
        );
    }

    nodeClass(node, base = "") {
        const classes = [base, "o_es_node"];
        if (this.editor.isSelected(node)) {
            classes.push("o_es_selected");
        }
        if (this.isHidden(node)) {
            classes.push("o_es_hidden");
        }
        const drop = this.editor.dropClass(node);
        if (drop) {
            classes.push(drop);
        }
        return classes.join(" ");
    }

    canDrag(node) {
        return DRAGGABLE_TAGS.includes(node.tag);
    }

    onNodePointerDown(ev, node) {
        if (!this.canDrag(node)) {
            return;
        }
        ev.stopPropagation();
        const label = node.tag === "field" ? this.label(node) : node.attrs.string || node.tag;
        this.editor.onPointerDown(ev, { kind: "move", node, label });
    }
}

export class FormCanvas extends BaseCanvas {
    static template = "expodo_studio.FormCanvas";

    setup() {
        super.setup();
        this.pages = useState({});
    }

    isLeafGroup(node) {
        return node.tag === "group" && !node.children.some((child) => child.tag === "group");
    }

    groupColumnClass(node) {
        const groups = node.children.filter((child) => child.tag === "group" && this.visible(child));
        return groups.length > 1 ? "col-lg-6" : "col-12";
    }

    isX2Many(node) {
        return X2MANY.includes(this.fieldInfo(node).type);
    }

    notebookPages(node) {
        return node.children.filter((child) => child.tag === "page" && this.visible(child));
    }

    activePage(node) {
        const pages = this.notebookPages(node);
        return pages.find((page) => page.key === this.pages[node.key]) || pages[0];
    }

    onTabClick(notebook, page) {
        if (this.activePage(notebook) === page) {
            this.editor.select(page);
        } else {
            this.pages[notebook.key] = page.key;
        }
    }

    addPage(notebook) {
        this.editor.applyOperation({
            type: "add_element",
            element: "page",
            target: notebook.path,
            position: "inside",
        });
    }

    elementLabel(node) {
        switch (node.tag) {
            case "button":
                return node.attrs.string || node.attrs.name || _t("Button");
            case "label":
                return (
                    node.attrs.string ||
                    (node.attrs.for && this.editor.fields[node.attrs.for]?.string) ||
                    ""
                );
            case "chatter":
                return _t("Chatter");
            case "widget":
                return node.attrs.name || _t("Widget");
            default:
                return node.attrs.string || node.tag;
        }
    }

    containerClass(node) {
        const cls = node.attrs.class || "";
        const classes = [`o_es_container o_es_tag_${node.tag}`];
        if (cls.includes("oe_title")) {
            classes.push("o_es_title");
        }
        if (cls.includes("oe_button_box")) {
            classes.push("o_es_button_box");
        }
        if (cls.includes("o_row") || cls.includes("d-flex") || node.tag === "span") {
            classes.push("o_es_inline");
        }
        return classes.join(" ");
    }
}

viewEditorRegistry.add("form", { label: _t("Form"), Canvas: FormCanvas, sequence: 10 });
