import { _t } from "@web/core/l10n/translation";

import { viewEditorRegistry } from "../core/registries";
import { BaseCanvas } from "./form_canvas";

const LIST_DRAGGABLE_TAGS = ["field", "button"];

export class ListCanvas extends BaseCanvas {
    static template = "expodo_studio.ListCanvas";

    hiddenAttr() {
        return "column_invisible";
    }

    get columns() {
        return this.root.children.filter(
            (node) => ["field", "button"].includes(node.tag) && this.visible(node)
        );
    }

    get sampleRows() {
        return [1, 2, 3];
    }

    canDrag(node) {
        return LIST_DRAGGABLE_TAGS.includes(node.tag);
    }

    columnLabel(node) {
        if (node.tag === "button") {
            return node.attrs.string || node.attrs.name || _t("Button");
        }
        return this.label(node);
    }

    optionalLabel(node) {
        if (node.attrs.optional === "show") {
            return _t("optional, shown");
        }
        if (node.attrs.optional === "hide") {
            return _t("optional, hidden");
        }
        return "";
    }
}

viewEditorRegistry.add("list", { label: _t("List"), Canvas: ListCanvas, sequence: 20 });
