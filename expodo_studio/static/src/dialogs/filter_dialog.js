import { Component, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { Dialog } from "@web/core/dialog/dialog";
import { DomainSelector } from "@web/core/domain_selector/domain_selector";

/**
 * Dialog to create a filter (label + domain) or a group by (field).
 */
export class FilterDialog extends Component {
    static template = "expodo_studio.FilterDialog";
    static components = { Dialog, DomainSelector };
    static props = {
        kind: String, // "filter" or "groupby"
        model: String,
        fields: Object,
        defaultField: { type: String, optional: true },
        onSave: Function,
        close: Function,
    };

    setup() {
        const field = this.props.defaultField && this.props.fields[this.props.defaultField];
        this.state = useState({
            label: field ? field.string : "",
            domain: "[]",
            field: this.props.defaultField || "",
            error: "",
            saving: false,
        });
    }

    get isGroupBy() {
        return this.props.kind === "groupby";
    }

    get title() {
        return this.isGroupBy ? _t("New group by") : _t("New filter");
    }

    get groupableFields() {
        return Object.values(this.props.fields)
            .filter((f) => f.groupable)
            .sort((a, b) => a.string.localeCompare(b.string));
    }

    onFieldChange(ev) {
        const previous = this.props.fields[this.state.field];
        this.state.field = ev.target.value;
        const field = this.props.fields[this.state.field];
        if (field && (!this.state.label || this.state.label === previous?.string)) {
            this.state.label = field.string;
        }
    }

    onDomainUpdate(domain) {
        this.state.domain = domain;
    }

    async save() {
        if (this.state.saving) {
            return;
        }
        if (this.isGroupBy && !this.state.field) {
            this.state.error = _t("Choose a field.");
            return;
        }
        if (!this.isGroupBy && !this.state.label.trim()) {
            this.state.error = _t("The label is required.");
            return;
        }
        this.state.saving = true;
        try {
            const ok = await this.props.onSave({
                kind: this.props.kind,
                label: this.state.label.trim(),
                domain: this.state.domain,
                field: this.state.field,
            });
            if (ok) {
                this.props.close();
            }
        } finally {
            this.state.saving = false;
        }
    }
}
