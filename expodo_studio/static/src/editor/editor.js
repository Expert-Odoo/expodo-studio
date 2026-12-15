import { Component, onWillStart, proxy, signal, useProps } from "@odoo/owl";
import { useLayoutEffect } from "@web/owl2/utils";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { browser } from "@web/core/browser/browser";
import { useService } from "@web/core/utils/hooks";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";

import { fieldNamesInArch, findNode, isAncestor, parseArch } from "../core/arch";
import { fieldTypeRegistry, toolbarRegistry, viewEditorRegistry } from "../core/registries";
import { FieldDialog } from "../dialogs/field_dialog";
import { MenuEditorDialog } from "../dialogs/menu_editor_dialog";
import { NewAppDialog } from "../dialogs/new_app_dialog";
import { PropertiesPanel } from "./properties_panel";
import { EDITOR_TAG, PARAMS_KEY, editorAction } from "../systray/studio_systray";
import { dropPosition, startPointerDrag } from "../core/pointer_drag";
import { isGroupByNode } from "./search_canvas";

const HIDDEN_FIELD_TYPES = ["properties", "properties_definition", "json", "many2one_reference"];

export class StudioEditor extends Component {
    static template = "expodo_studio.Editor";
    static components = { PropertiesPanel };
    props = useProps();

    setup() {
        this.orm = useService("orm");
        this.dialog = useService("dialog");
        this.notification = useService("notification");
        this.params = this.props.action?.params || {};
        if (!this.params.return_url) {
            // page reloaded: the router only gives back its own params
            try {
                this.params = JSON.parse(browser.sessionStorage.getItem(PARAMS_KEY) || "{}");
            } catch {
                this.params = {};
            }
        }
        this.state = proxy({
            data: null,
            tree: null,
            selectedKey: null,
            showInvisible: false,
            tab: "add",
            fieldFilter: "",
            dropHint: null,
            loading: false,
            version: 0,
        });
        this._drag = { payload: null };
        // each tab of the sidebar starts at its top
        this.sidebarRef = signal.ref();
        useLayoutEffect(
            () => {
                if (this.sidebarRef()) {
                    this.sidebarRef().scrollTop = 0;
                }
            },
            () => [this.state.tab, this.state.selectedKey]
        );
        this.sectionHandler = null;
        this.elementLabels = {
            related: _t("Related field"),
            separator: _t("Section title"),
            group: _t("Two columns"),
            notebook: _t("Tabs"),
        };
        onWillStart(async () => {
            if (this.props.action && this.props.action.target !== "fullscreen") {
                // reopened from the URL: show it full screen again
                this.env.services.action.doAction(editorAction(this.params), {
                    clearBreadcrumbs: true,
                });
                return;
            }
            if (this.params.model) {
                await this.load(this.params.view_type || "form");
            }
        });
    }

    // ------------------------------------------------------------------
    // Getters
    // ------------------------------------------------------------------

    // shared by the views of the editor used by the canvases
    get dragging() {
        return this._drag.payload;
    }

    set dragging(payload) {
        this._drag.payload = payload;
    }

    get model() {
        return this.params.model;
    }

    get viewType() {
        return this.state.data?.view_type;
    }

    get fields() {
        return this.state.data?.fields || {};
    }

    get Canvas() {
        return viewEditorRegistry.get(this.viewType, null)?.Canvas;
    }

    get viewTabs() {
        const types = this.state.data?.view_types || [];
        return viewEditorRegistry
            .getEntries()
            .filter(([type]) => types.includes(type))
            .map(([type, info]) => ({ type, label: info.label, sequence: info.sequence || 10 }))
            .sort((a, b) => a.sequence - b.sequence);
    }

    get fieldTypes() {
        const types = this.state.data?.field_types || [];
        return fieldTypeRegistry
            .getEntries()
            .filter(([type]) => types.includes(type))
            .map(([type, info]) => ({ type, ...info }))
            .sort((a, b) => a.sequence - b.sequence);
    }

    get existingFields() {
        const inView = fieldNamesInArch(this.state.tree);
        const filter = this.state.fieldFilter.trim().toLowerCase();
        return Object.values(this.fields)
            .filter(
                (f) =>
                    !inView.has(f.name) &&
                    f.name !== "id" &&
                    !HIDDEN_FIELD_TYPES.includes(f.type) &&
                    (!filter ||
                        f.string.toLowerCase().includes(filter) ||
                        f.name.toLowerCase().includes(filter))
            )
            .sort((a, b) => a.string.localeCompare(b.string));
    }

    get toolbarItems() {
        return toolbarRegistry
            .getAll()
            .filter((item) => !item.isVisible || item.isVisible(this))
            .sort((a, b) => (a.sequence || 100) - (b.sequence || 100));
    }

    get selectedNode() {
        if (!this.state.selectedKey || !this.state.tree) {
            return null;
        }
        return findNode(this.state.tree, (node) => node.key === this.state.selectedKey);
    }

    get selectedField() {
        const node = this.selectedNode;
        return node?.tag === "field" ? this.fields[node.attrs.name] || null : null;
    }

    fieldLabel(node) {
        return node.attrs.string || this.fields[node.attrs.name]?.string || node.attrs.name;
    }

    // ------------------------------------------------------------------
    // Server calls
    // ------------------------------------------------------------------

    async call(method, args) {
        this.state.loading = true;
        try {
            return await this.orm.call("expodo.studio", method, args);
        } catch (error) {
            this.notification.add(error.data?.message || error.message || String(error), {
                title: _t("Expodo Studio"),
                type: "danger",
            });
            return null;
        } finally {
            this.state.loading = false;
        }
    }

    viewIdFor(viewType) {
        if (this.state.data?.view_type === viewType) {
            return this.state.data.view_id;
        }
        const view = (this.params.views || []).find(([, type]) => type === viewType);
        return (view && view[0]) || false;
    }

    async load(viewType) {
        const data = await this.call("get_editor_data", [
            this.model,
            viewType,
            this.viewIdFor(viewType),
        ]);
        if (data) {
            this.state.selectedKey = null;
            this.state.tab = "add";
            this.setData(data);
            browser.sessionStorage.setItem(
                PARAMS_KEY,
                JSON.stringify({ ...this.params, view_type: viewType })
            );
        }
    }

    setData(data, reselect = null) {
        this.state.data = data;
        this.state.tree = parseArch(data.arch);
        this.state.version++;
        this.state.selectedKey = null;
        if (reselect) {
            const node = findNode(this.state.tree, reselect);
            if (node) {
                this.state.selectedKey = node.key;
            }
        }
        if (!this.state.selectedKey && this.state.tab === "properties") {
            this.state.tab = "add";
        }
    }

    reselectPredicate(fieldName) {
        return (node) => node.tag === "field" && node.attrs.name === fieldName;
    }

    async applyOperation(operation, reselectField = null) {
        const current = this.selectedNode;
        const fieldName = reselectField || (current?.tag === "field" ? current.attrs.name : null);
        const data = await this.call("apply_view_operation", [
            this.model,
            this.viewType,
            this.state.data.view_id,
            operation,
        ]);
        if (data) {
            this.setData(data, fieldName ? this.reselectPredicate(fieldName) : null);
            if (this.state.selectedKey) {
                this.state.tab = "properties";
            }
            return true;
        }
        return false;
    }

    applyAttributes(node, attrs) {
        return this.applyOperation({ type: "attributes", target: node.path, attrs });
    }

    async removeNode(node) {
        await this.applyOperation({ type: "remove", target: node.path });
        this.state.selectedKey = null;
        this.state.tab = "add";
    }

    async updateField(name, values) {
        if (values.selection) {
            const count = await this.call("selection_usage", [this.model, name, values.selection]);
            if (count) {
                const confirmed = await new Promise((resolve) => {
                    this.dialog.add(
                        ConfirmationDialog,
                        {
                            title: _t("Remove options"),
                            body: _t(
                                "%s record(s) use an option you removed. Their value will be emptied. Continue?",
                                count
                            ),
                            confirmLabel: _t("Remove"),
                            cancelLabel: _t("Cancel"),
                            confirm: () => resolve(true),
                            cancel: () => resolve(false),
                        },
                        { onClose: () => resolve(false) }
                    );
                });
                if (!confirmed) {
                    return false;
                }
            }
        }
        const result = await this.call("update_field", [this.model, name, values]);
        if (result) {
            await this.reload();
            this.notification.add(_t("Field saved."), { type: "success" });
        }
        return result;
    }

    async reload() {
        const node = this.selectedNode;
        const data = await this.call("get_editor_data", [
            this.model,
            this.viewType,
            this.state.data.view_id,
        ]);
        if (data) {
            this.setData(
                data,
                node?.tag === "field" ? this.reselectPredicate(node.attrs.name) : null
            );
            if (this.state.selectedKey) {
                this.state.tab = "properties";
            }
        }
    }

    // ------------------------------------------------------------------
    // Selection
    // ------------------------------------------------------------------

    setTab(tab) {
        if (tab === "properties" && !this.selectedNode) {
            return;
        }
        this.state.tab = tab;
    }

    select(node) {
        this.state.selectedKey = node.key;
        this.state.tab = "properties";
    }

    isSelected(node) {
        return this.state.selectedKey === node.key;
    }

    // ------------------------------------------------------------------
    // Drag and drop
    // ------------------------------------------------------------------

    onPointerDown(ev, payload) {
        startPointerDrag(ev, {
            label: payload.label,
            onStart: () => {
                this.dragging = payload;
            },
            onMove: (e, el) => this.updateDropHint(e, el),
            onDrop: (e, el) => {
                this.updateDropHint(e, el);
                this.finishDrop();
            },
            onCancel: () => this.onDragEnd(),
        });
    }

    onDragEnd() {
        this.dragging = null;
        this.state.dropHint = null;
    }

    updateDropHint(ev, el) {
        let hint = null;
        if (el && this.dragging) {
            const key = el.dataset.esDrop;
            if (key.startsWith("section_")) {
                const section = key.slice(8);
                if (this.sectionHandler?.acceptsInSection(section)) {
                    hint = { key, position: "inside", section };
                }
            } else {
                const node = findNode(this.state.tree, (n) => n.key === key);
                const position = node && dropPosition(el, ev.clientX, ev.clientY);
                if (node && this.canDrop(node, position)) {
                    hint = { key, position };
                }
            }
        }
        const current = this.state.dropHint;
        if (!hint && current) {
            this.state.dropHint = null;
        } else if (hint && (!current || current.key !== hint.key || current.position !== hint.position)) {
            this.state.dropHint = hint;
        }
    }

    canDrop(node, position) {
        const payload = this.dragging;
        if (!payload) {
            return false;
        }
        if (position === "inside" && node.tag === "field") {
            return false;
        }
        if (payload.kind === "element" && this.viewType !== "form") {
            return false;
        }
        if (payload.kind === "move") {
            const source = payload.node;
            if (source.key === node.key || isAncestor(source, node)) {
                return false;
            }
        }
        if (this.viewType === "list" && node.tag !== "list" && node.parent?.tag !== "list") {
            return false;
        }
        if (this.viewType === "search") {
            if (["new", "element"].includes(payload.kind) || position === "inside") {
                return false;
            }
            if (payload.kind === "existing") {
                return node.tag === "field";
            }
            const source = payload.node;
            return source.tag === node.tag && isGroupByNode(source) === isGroupByNode(node);
        }
        return true;
    }

    dropClass(node) {
        const hint = this.state.dropHint;
        if (!hint || hint.key !== node.key) {
            return "";
        }
        return `o_es_drop_${hint.position}`;
    }

    async finishDrop() {
        const hint = this.state.dropHint;
        const payload = this.dragging;
        this.onDragEnd();
        if (!payload || !hint) {
            return;
        }
        if (hint.section) {
            await this.sectionHandler?.dropInSection(hint.section, payload);
            return;
        }
        const node = findNode(this.state.tree, (n) => n.key === hint.key);
        if (node) {
            await this.dropPayload(payload, node, hint.position);
        }
    }

    async dropPayload(payload, target, position) {
        switch (payload.kind) {
            case "new":
                this.dialog.add(FieldDialog, {
                    ttype: payload.ttype,
                    model: this.model,
                    onSave: async (values) => {
                        const name = await this.call("create_field", [this.model, values]);
                        if (!name) {
                            return false;
                        }
                        await this.applyOperation(
                            { type: "add_field", field: name, target: target.path, position },
                            name
                        );
                        this.notification.add(_t("The field has been created."), {
                            type: "success",
                        });
                        return true;
                    },
                });
                break;
            case "existing":
                await this.applyOperation(
                    { type: "add_field", field: payload.field, target: target.path, position },
                    payload.field
                );
                break;
            case "move":
                await this.applyOperation({
                    type: "move",
                    source: payload.node.path,
                    target: target.path,
                    position,
                });
                break;
            case "element":
                await this.applyOperation({
                    type: "add_element",
                    element: payload.element,
                    target: target.path,
                    position,
                });
                break;
        }
    }

    // ------------------------------------------------------------------
    // Toolbar
    // ------------------------------------------------------------------

    async switchView(viewType) {
        if (viewType !== this.viewType) {
            await this.load(viewType);
        }
    }

    openMenuEditor() {
        if (!this.params.app_id) {
            this.notification.add(_t("Open an application first to edit its menus."), {
                type: "warning",
            });
            return;
        }
        this.dialog.add(MenuEditorDialog, {
            appId: this.params.app_id,
        });
    }

    openNewApp() {
        this.dialog.add(NewAppDialog, {
            onCreated: (result) => {
                browser.location.href = `/odoo/action-${result.action_id}`;
            },
        });
    }

    resetView() {
        this.dialog.add(ConfirmationDialog, {
            title: _t("Reset this view"),
            body: _t(
                "All the changes made with Expodo Studio on this view will be removed. The custom fields are kept. Continue?"
            ),
            confirmLabel: _t("Reset"),
            cancelLabel: _t("Cancel"),
            cancel: () => {},
            confirm: async () => {
                const data = await this.call("reset_view", [
                    this.model,
                    this.viewType,
                    this.state.data.view_id,
                ]);
                if (data) {
                    this.setData(data);
                }
            },
            cancel: () => {},
        });
    }

    close() {
        const url = this.params.return_url || "/odoo";
        if (url === browser.location.href) {
            browser.location.reload();
        } else {
            browser.location.href = url;
        }
    }
}

registry.category("actions").add(EDITOR_TAG, StudioEditor);
