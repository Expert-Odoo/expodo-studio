import { Component, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { Dialog } from "@web/core/dialog/dialog";
import { useService } from "@web/core/utils/hooks";

export const APP_COLORS = [
    "#2E86AB", "#875A7B", "#00A09D", "#E46E78", "#F4A261",
    "#5B8C5A", "#6C63FF", "#374151",
];

/**
 * Create a simple application: a model with a name, its form, list and
 * search views, an action and its menus.
 */
export class NewAppDialog extends Component {
    static template = "expodo_studio.NewAppDialog";
    static components = { Dialog };
    static props = {
        onCreated: Function,
        close: Function,
    };

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.colors = APP_COLORS;
        this.state = useState({
            appName: "",
            modelName: "",
            color: APP_COLORS[0],
            saving: false,
            error: "",
        });
    }

    get letter() {
        return (this.state.appName.trim()[0] || "A").toUpperCase();
    }

    async create() {
        if (!this.state.appName.trim()) {
            this.state.error = _t("The application name is required.");
            return;
        }
        if (this.state.saving) {
            return;
        }
        this.state.saving = true;
        this.state.error = "";
        try {
            const result = await this.orm.call("expodo.studio", "create_app", [
                {
                    app_name: this.state.appName,
                    model_name: this.state.modelName,
                    color: this.state.color,
                },
            ]);
            this.notification.add(_t("The application has been created."), { type: "success" });
            this.props.close();
            this.props.onCreated(result);
        } catch (error) {
            this.state.error = error.data?.message || error.message;
        } finally {
            this.state.saving = false;
        }
    }
}
