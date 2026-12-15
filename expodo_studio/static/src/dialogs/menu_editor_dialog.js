import { Component, onWillStart, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { Dialog } from "@web/core/dialog/dialog";
import { rpcBus } from "@web/core/network/rpc";
import { useService } from "@web/core/utils/hooks";

import { findModel, loadModels } from "./field_dialog";
import { dropPosition, startPointerDrag } from "../core/pointer_drag";

let newMenuIndex = 0;

function toItem(menu) {
    return {
        key: menu.id,
        name: menu.name,
        action: menu.action,
        custom: menu.custom,
        model: false,
        children: menu.children.map(toItem),
    };
}

/**
 * Edit the menus of an application: rename, reorder and nest by drag and
 * drop, add (optionally opening a model) and delete.
 */
export class MenuEditorDialog extends Component {
    static template = "expodo_studio.MenuEditorDialog";
    static components = { Dialog };
    static props = {
        appId: Number,
        close: Function,
    };

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.menu = useService("menu");
        this.state = useState({
            root: null,
            deleted: [],
            newName: "",
            newModel: "",
            dropHint: null,
            saving: false,
        });
        this.dragging = null;
        this.models = [];
        onWillStart(async () => {
            const [tree, models] = await Promise.all([
                this.orm.call("expodo.studio", "get_menu_tree", [this.props.appId]),
                loadModels(this.orm),
            ]);
            this.state.root = toItem(tree);
            this.models = models;
        });
    }

    findModel(text) {
        return findModel(this.models, text);
    }

    findParent(item, root = this.state.root) {
        for (const child of root.children) {
            if (child === item) {
                return root;
            }
            const found = this.findParent(item, child);
            if (found) {
                return found;
            }
        }
        return null;
    }

    contains(item, other) {
        return item.children.some((child) => child === other || this.contains(child, other));
    }

    // drag and drop ----------------------------------------------------

    findItem(key, root = this.state.root) {
        if (String(root.key) === key) {
            return root;
        }
        for (const child of root.children) {
            const found = this.findItem(key, child);
            if (found) {
                return found;
            }
        }
        return null;
    }

    onPointerDown(ev, item) {
        startPointerDrag(ev, {
            label: item.name,
            onStart: () => {
                this.dragging = item;
            },
            onMove: (e, el) => this.updateHint(e, el),
            onDrop: (e, el) => {
                this.updateHint(e, el);
                this.drop();
            },
            onCancel: () => this.onDragEnd(),
        });
    }

    onDragEnd() {
        this.dragging = null;
        this.state.dropHint = null;
    }

    updateHint(ev, el) {
        const source = this.dragging;
        const item = el && this.findItem(el.dataset.esDrop);
        if (!source || !item || item === source || item === this.state.root || this.contains(source, item)) {
            this.state.dropHint = null;
            return;
        }
        const position = dropPosition(el, ev.clientX, ev.clientY, "y3");
        const hint = this.state.dropHint;
        if (!hint || hint.item !== item || hint.position !== position) {
            this.state.dropHint = { item, position };
        }
    }

    dropClass(item) {
        const hint = this.state.dropHint;
        return hint && hint.item === item ? `o_es_drop_${hint.position}` : "";
    }

    drop() {
        const source = this.dragging;
        const hint = this.state.dropHint;
        this.onDragEnd();
        if (!source || !hint) {
            return;
        }
        const item = hint.item;
        const oldParent = this.findParent(source);
        oldParent.children.splice(oldParent.children.indexOf(source), 1);
        if (hint.position === "inside") {
            item.children.push(source);
        } else {
            const parent = this.findParent(item);
            const index = parent.children.indexOf(item);
            parent.children.splice(hint.position === "before" ? index : index + 1, 0, source);
        }
    }

    // edition -------------------------------------------------------------

    addMenu() {
        const name = this.state.newName.trim();
        if (!name) {
            return;
        }
        const typed = this.state.newModel.trim();
        const found = typed && this.findModel(typed);
        if (typed && !found) {
            this.notification.add(_t("Unknown model: %s", typed), { type: "warning" });
            return;
        }
        const model = found ? found.model : false;
        this.state.root.children.push({
            key: `new_${++newMenuIndex}`,
            name,
            action: found ? found.name : "",
            custom: true,
            model: model || false,
            children: [],
        });
        this.state.newName = "";
        this.state.newModel = "";
    }

    removeMenu(item) {
        const parent = this.findParent(item);
        parent.children.splice(parent.children.indexOf(item), 1);
        const collect = (menu) => {
            if (typeof menu.key === "number") {
                this.state.deleted.push(menu.key);
            }
            menu.children.forEach(collect);
        };
        collect(item);
    }

    flatten() {
        const items = [];
        const root = this.state.root;
        items.push({ key: root.key, name: root.name, parent_key: false });
        const visit = (parent) => {
            parent.children.forEach((child, index) => {
                items.push({
                    key: child.key,
                    name: child.name,
                    parent_key: parent.key,
                    sequence: (index + 1) * 10,
                    model: child.model,
                });
                visit(child);
            });
        };
        visit(root);
        return items;
    }

    async save() {
        if (this.state.saving) {
            return;
        }
        this.state.saving = true;
        try {
            await this.orm.call("expodo.studio", "save_menu_tree", [
                this.props.appId,
                this.flatten(),
                this.state.deleted,
            ]);
            // renamed menus rename their action: drop the cached actions
            // so that the breadcrumb shows the new name
            rpcBus.trigger("CLEAR-CACHES", "/web/action/load");
            await this.menu.reload();
            this.notification.add(_t("Menus saved."), { type: "success" });
            this.props.close();
        } catch (error) {
            this.notification.add(error.data?.message || error.message, { type: "danger" });
        } finally {
            this.state.saving = false;
        }
    }
}
