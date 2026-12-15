import { Component, useEffect, useRef, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";

import { isExpression, isTrue } from "../core/arch";
import { fieldTypeRegistry } from "../core/registries";
import { DomainSelectorDialog } from "@web/core/domain_selector_dialog/domain_selector_dialog";

const LABELLED_TAGS = ["field", "group", "separator", "page", "button", "filter"];

export class PropertiesPanel extends Component {
    static template = "expodo_studio.PropertiesPanel";
    static props = {
        editor: Object,
        node: Object,
        field: { type: [Object, { value: null }], optional: true },
    };

    setup() {
        this.optionsRef = useRef("options");
        this.focusNewOption = false;
        useEffect(() => {
            if (this.focusNewOption) {
                this.focusNewOption = false;
                const inputs = this.optionsRef.el?.querySelectorAll(".o_es_option_label");
                inputs?.[inputs.length - 1]?.focus();
            }
        });
        const attrs = this.props.node.attrs;
        const field = this.props.field;
        this.state = useState({
            string: attrs.string || "",
            help: attrs.help || "",
            placeholder: attrs.placeholder || "",
            // field definition (custom fields)
            fieldLabel: field?.string || "",
            fieldHelp: field?.help || "",
            fieldRequired: !!field?.required,
            options: (field?.selection || []).map(([value, label]) => ({ value, label })),
            expression: field?.expression || "",
            depends: field?.depends || "",
        });
    }

    get editor() {
        return this.props.editor;
    }

    get node() {
        return this.props.node;
    }

    get field() {
        return this.props.field;
    }

    get isList() {
        return this.editor.viewType === "list";
    }

    get hiddenAttr() {
        return this.isList ? "column_invisible" : "invisible";
    }

    get title() {
        const node = this.node;
        if (node.tag === "field") {
            return this.editor.fieldLabel(node);
        }
        const labels = {
            group: _t("Group"),
            separator: _t("Section title"),
            page: _t("Tab"),
            notebook: _t("Tabs"),
            button: _t("Button"),
            label: _t("Label"),
            filter: this.isGroupBy ? _t("Group by") : _t("Filter"),
        };
        return node.attrs.string || labels[node.tag] || node.tag;
    }

    get typeLabel() {
        const type = this.field?.type;
        return fieldTypeRegistry.get(type, null)?.label || type;
    }

    get hasLabel() {
        return LABELLED_TAGS.includes(this.node.tag);
    }

    get isSearch() {
        return this.editor.viewType === "search";
    }

    get isFilter() {
        return this.node.tag === "filter" && !this.isGroupBy;
    }

    get isGroupBy() {
        return this.node.tag === "filter" && (this.node.attrs.context || "").includes("group_by");
    }

    get fieldKind() {
        if (this.field?.related) {
            return _t("Related field: %s", this.field.related);
        }
        if (this.field?.computed) {
            return _t("Computed field");
        }
        return "";
    }

    get canEditDefinition() {
        return this.field?.custom && !this.field.related;
    }

    editDomain() {
        this.editor.dialog.add(DomainSelectorDialog, {
            resModel: this.editor.model,
            domain: this.node.attrs.domain || "[]",
            title: _t("Filter domain"),
            isDebugMode: true,
            onConfirm: (domain) => this.editor.applyAttributes(this.node, { domain }),
        });
    }

    get canRemove() {
        return !["form", "list", "sheet", "header"].includes(this.node.tag);
    }

    flag(attr) {
        const value = this.node.attrs[attr];
        if (attr === "required" && value === undefined && this.field) {
            return !!this.field.required;
        }
        return isTrue(value);
    }

    condition(attr) {
        const value = this.node.attrs[attr];
        return value && isExpression(value) ? value : "";
    }

    isFieldAlwaysRequired() {
        return this.field?.required;
    }

    // ------------------------------------------------------------------
    // View attributes
    // ------------------------------------------------------------------

    saveAttr(attr, value) {
        if ((this.node.attrs[attr] || "") === value) {
            return;
        }
        this.editor.applyAttributes(this.node, { [attr]: value });
    }

    onToggle(attr, ev) {
        this.editor.applyAttributes(this.node, { [attr]: ev.target.checked ? "True" : "" });
    }

    onOptionalChange(ev) {
        this.editor.applyAttributes(this.node, { optional: ev.target.value });
    }

    remove() {
        this.editor.removeNode(this.node);
    }

    // ------------------------------------------------------------------
    // Field definition
    // ------------------------------------------------------------------

    addOption() {
        this.state.options.push({ value: false, label: "" });
        this.focusNewOption = true;
    }

    removeOption(index) {
        this.state.options.splice(index, 1);
    }

    moveOption(index, delta) {
        const options = this.state.options;
        const target = index + delta;
        if (target < 0 || target >= options.length) {
            return;
        }
        [options[index], options[target]] = [options[target], options[index]];
    }

    saveField() {
        const values = {
            label: this.state.fieldLabel,
            help: this.state.fieldHelp,
            required: this.state.fieldRequired,
        };
        if (this.field.computed) {
            values.expression = this.state.expression;
            values.depends = this.state.depends;
            delete values.required;
        }
        if (this.field.type === "selection" && !this.field.computed) {
            values.selection = this.state.options
                .filter((option) => option.label.trim())
                .map((option) => [option.value || false, option.label]);
        }
        this.editor.updateField(this.field.name, values);
    }
}
