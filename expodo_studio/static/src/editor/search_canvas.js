import { onWillUnmount } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";

import { hasFieldAncestor, walk } from "../core/arch";
import { viewEditorRegistry } from "../core/registries";
import { FilterDialog } from "../dialogs/filter_dialog";
import { BaseCanvas } from "./form_canvas";

export function isGroupByNode(node) {
    return node.tag === "filter" && (node.attrs.context || "").includes("group_by");
}

/**
 * Search view editor: search fields, filters and group by options.
 */
export class SearchCanvas extends BaseCanvas {
    static template = "expodo_studio.SearchCanvas";

    setup() {
        super.setup();
        const editor = this.props.editor;
        editor.sectionHandler = this;
        onWillUnmount(() => {
            if (editor.sectionHandler === this) {
                editor.sectionHandler = null;
            }
        });
    }

    collect(predicate) {
        const nodes = [];
        walk(this.root, (node) => {
            if (predicate(node) && !hasFieldAncestor(node) && this.visible(node)) {
                nodes.push(node);
            }
        });
        return nodes;
    }

    get fieldNodes() {
        return this.collect((node) => node.tag === "field");
    }

    get filterNodes() {
        return this.collect((node) => node.tag === "filter" && !isGroupByNode(node));
    }

    get groupByNodes() {
        return this.collect(isGroupByNode);
    }

    canDrag(node) {
        return ["field", "filter"].includes(node.tag);
    }

    nodesOf(section) {
        if (section === "fields") {
            return this.fieldNodes;
        }
        return section === "groupby" ? this.groupByNodes : this.filterNodes;
    }

    filterLabel(node) {
        return node.attrs.string || node.attrs.name || _t("Filter");
    }

    acceptsInSection(section) {
        const payload = this.editor.dragging;
        if (!payload) {
            return false;
        }
        if (payload.kind === "existing") {
            if (section === "fields") {
                return true;
            }
            return section === "groupby" && !!this.editor.fields[payload.field]?.groupable;
        }
        if (payload.kind === "move") {
            const node = payload.node;
            if (section === "fields") {
                return node.tag === "field";
            }
            if (section === "groupby") {
                return isGroupByNode(node);
            }
            return node.tag === "filter" && !isGroupByNode(node);
        }
        return false;
    }

    sectionKey(section) {
        return `section_${section}`;
    }

    sectionDropClass(section) {
        const hint = this.editor.state.dropHint;
        return hint && hint.key === this.sectionKey(section) ? "o_es_drop_inside" : "";
    }

    async dropInSection(section, payload) {
        const last = this.nodesOf(section).at(-1);
        const target = last ? { target: last.path, position: "after" } : null;
        if (payload.kind === "existing" && section === "groupby") {
            await this.editor.applyOperation({
                type: "add_filter",
                kind: "groupby",
                field: payload.field,
                ...(target || {}),
            });
        } else if (payload.kind === "existing") {
            await this.editor.applyOperation(
                {
                    type: "add_field",
                    field: payload.field,
                    ...(target || { target: this.root.path, position: "inside" }),
                },
                payload.field
            );
        } else if (payload.kind === "move") {
            await this.editor.applyOperation({
                type: "move",
                source: payload.node.path,
                ...(target || { target: this.root.path, position: "inside" }),
            });
        }
    }

    addFilter(kind) {
        this.editor.dialog.add(FilterDialog, {
            kind,
            model: this.editor.model,
            fields: this.editor.fields,
            onSave: (values) => this.editor.applyOperation({ type: "add_filter", ...values }),
        });
    }
}

viewEditorRegistry.add("search", { label: _t("Search"), Canvas: SearchCanvas, sequence: 30 });
