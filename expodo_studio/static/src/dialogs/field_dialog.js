import { Component, onWillStart, useEffect, useRef, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { Dialog } from "@web/core/dialog/dialog";
import { ModelFieldSelector } from "@web/core/model_field_selector/model_field_selector";
import { useAutofocus, useService } from "@web/core/utils/hooks";

import { fieldTypeRegistry } from "../core/registries";

const COMPUTED_TYPES = ["char", "text", "integer", "float", "date", "datetime", "boolean"];
const RELATED_TYPES = [
    "char", "text", "integer", "float", "date", "datetime", "boolean", "selection", "many2one",
];

let modelsCache = null;

export function slugify(value) {
    return (value || "")
        .normalize("NFKD")
        .replace(/[̀-ͯ]/g, "")
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, "_")
        .replace(/^_+|_+$/g, "")
        .slice(0, 40);
}

export async function loadModels(orm) {
    if (!modelsCache) {
        const models = await orm.call("expodo.studio", "get_models", []);
        const counts = {};
        for (const m of models) {
            counts[m.name] = (counts[m.name] || 0) + 1;
        }
        // the label of the model, with its technical name only when two
        // models share the same label
        modelsCache = models.map((m) => ({
            ...m,
            label: counts[m.name] > 1 ? `${m.name} (${m.model})` : m.name,
        }));
    }
    return modelsCache;
}

/** The model typed by the user: its label (any case) or its technical name. */
export function findModel(models, text) {
    const typed = (text || "").trim();
    const lower = typed.toLowerCase();
    return (
        models.find((m) => m.label === typed) ||
        models.find((m) => m.label.toLowerCase() === lower) ||
        models.find((m) => m.model === typed)
    );
}

/**
 * Dialog to create a field: simple, computed (formula) or related.
 */
export class FieldDialog extends Component {
    static template = "expodo_studio.FieldDialog";
    static components = { Dialog, ModelFieldSelector };
    static props = {
        ttype: String,
        model: String,
        onSave: Function,
        close: Function,
    };

    setup() {
        this.orm = useService("orm");
        const related = this.props.ttype === "related";
        this.state = useState({
            mode: related ? "related" : "simple",
            label: "",
            name: "",
            nameEdited: false,
            help: "",
            required: false,
            options: [{ label: "" }, { label: "" }],
            relation: "",
            expression: "",
            depends: "",
            store: false,
            related: "",
            saving: false,
            error: "",
        });
        this.models = [];
        useAutofocus();
        this.optionsRef = useRef("options");
        this.focusNewOption = false;
        useEffect(() => {
            if (this.focusNewOption) {
                this.focusNewOption = false;
                const inputs = this.optionsRef.el?.querySelectorAll(".o_es_option_label");
                inputs?.[inputs.length - 1]?.focus();
            }
        });
        onWillStart(async () => {
            if (this.props.ttype === "many2one") {
                this.models = await loadModels(this.orm);
            }
        });
    }

    get title() {
        if (this.state.mode === "related") {
            return _t("New related field");
        }
        return _t("New field: %s", this.typeLabel);
    }

    get typeLabel() {
        return fieldTypeRegistry.get(this.props.ttype, null)?.label || this.props.ttype;
    }

    get canCompute() {
        return COMPUTED_TYPES.includes(this.props.ttype);
    }

    get technicalName() {
        return this.state.nameEdited ? this.state.name : `x_studio_${slugify(this.state.label)}`;
    }

    onNameInput(ev) {
        this.state.nameEdited = true;
        this.state.name = ev.target.value;
    }

    addOption() {
        this.state.options.push({ label: "" });
        this.focusNewOption = true;
    }

    removeOption(index) {
        this.state.options.splice(index, 1);
    }

    filterRelated(fieldDef) {
        return RELATED_TYPES.includes(fieldDef.type) || ["one2many", "many2many"].includes(fieldDef.type);
    }

    onRelatedUpdate(path) {
        this.state.related = path;
    }

    validate() {
        const s = this.state;
        if (!s.label.trim()) {
            return _t("The label is required.");
        }
        if (s.mode === "related" && !s.related.includes(".")) {
            return _t("Choose a field reached through a relation.");
        }
        if (s.mode === "computed" && !s.expression.trim()) {
            return _t("The formula is required.");
        }
        if (s.mode === "simple" && this.props.ttype === "selection") {
            const labels = s.options.map((o) => o.label.trim().toLowerCase()).filter(Boolean);
            if (!labels.length) {
                return _t("Add at least one option.");
            }
            if (new Set(labels).size !== labels.length) {
                return _t("Two options cannot have the same label.");
            }
        }
        if (s.mode === "simple" && this.props.ttype === "many2one" &&
            !findModel(this.models, s.relation)) {
            return _t("Choose the related model.");
        }
        return "";
    }

    onKeydown(ev) {
        // Enter validates the dialog, except in a text area and in an input
        // with suggestions (Enter picks the suggestion there)
        if (ev.key === "Enter" && ev.target.tagName === "INPUT" && !ev.target.getAttribute("list")) {
            ev.preventDefault();
            this.save();
        }
    }

    async save() {
        const error = this.validate();
        this.state.error = error;
        if (error || this.state.saving) {
            return;
        }
        const s = this.state;
        const values = {
            mode: s.mode,
            ttype: this.props.ttype,
            label: s.label.trim(),
            name: s.nameEdited ? s.name.trim() : false,
            help: s.help,
            required: s.required,
        };
        if (s.mode === "simple" && this.props.ttype === "selection") {
            values.selection = s.options.map((o) => o.label).filter((l) => l.trim());
        }
        if (s.mode === "simple" && this.props.ttype === "many2one") {
            values.relation = findModel(this.models, s.relation).model;
        }
        if (s.mode === "computed") {
            values.expression = s.expression;
            values.depends = s.depends;
            values.store = s.store;
        }
        if (s.mode === "related") {
            values.related = s.related;
            values.store = s.store;
        }
        s.saving = true;
        try {
            const ok = await this.props.onSave(values);
            if (ok) {
                this.props.close();
            }
        } finally {
            s.saving = false;
        }
    }
}
