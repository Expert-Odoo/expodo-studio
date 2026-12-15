import { _t } from "@web/core/l10n/translation";
import { fieldTypeRegistry } from "./registries";

fieldTypeRegistry
    .add("char", { label: _t("Text"), icon: "fa-font", sequence: 10 })
    .add("text", { label: _t("Multiline text"), icon: "fa-align-left", sequence: 20 })
    .add("integer", { label: _t("Integer"), icon: "fa-hashtag", sequence: 30 })
    .add("float", { label: _t("Decimal"), icon: "fa-percent", sequence: 40 })
    .add("date", { label: _t("Date"), icon: "fa-calendar", sequence: 50 })
    .add("datetime", { label: _t("Date and time"), icon: "fa-clock-o", sequence: 60 })
    .add("selection", { label: _t("Selection"), icon: "fa-list-ul", sequence: 70 })
    .add("boolean", { label: _t("Checkbox"), icon: "fa-check-square-o", sequence: 80 })
    .add("many2one", { label: _t("Many2one"), icon: "fa-link", sequence: 90 });

/** Sample value displayed in the canvas for a field type. */
export function sampleValue(type) {
    switch (type) {
        case "integer":
            return "0";
        case "float":
        case "monetary":
            return "0,00";
        case "date":
            return "14/12/2026";
        case "datetime":
            return "14/12/2026 09:00";
        case "boolean":
            return "";
        default:
            return "";
    }
}
