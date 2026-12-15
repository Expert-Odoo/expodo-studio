import { Component, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { browser } from "@web/core/browser/browser";
import { rpcBus } from "@web/core/network/rpc";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";
import { viewEditorRegistry } from "../core/registries";

export const EDITOR_TAG = "expodo_studio.editor";
// kept for the session so that a reload of the page reopens the same screen
export const PARAMS_KEY = "expodo_studio.params";

// Methods that only read: every other call changes views, fields or menus,
// so the views and actions cached by the web client (also across page
// reloads) must be dropped.
// Add-ons add their own read methods to this list.
export const READ_METHODS = ["get_editor_data", "get_models", "get_menu_tree", "selection_usage"];

rpcBus.addEventListener("RPC:RESPONSE", (ev) => {
    const { model, method } = ev.detail.data?.params || {};
    if (model === "expodo.studio" && !ev.detail.error && !READ_METHODS.includes(method)) {
        rpcBus.trigger("CLEAR-CACHES");
    }
});

export function editorAction(params) {
    return {
        type: "ir.actions.client",
        tag: EDITOR_TAG,
        target: "fullscreen",
        name: _t("Expodo Studio"),
        params,
    };
}

/**
 * Open the Studio editor on the current screen.
 */
export function openStudio(env, extraParams = {}) {
    const actionService = env.services.action;
    const controller = actionService.currentController;
    const action = controller?.action || {};
    const params = {
        return_url: browser.location.href,
        app_id: env.services.menu.getCurrentApp()?.id || false,
        ...extraParams,
    };
    if (action.type === "ir.actions.act_window" && action.res_model) {
        params.model = action.res_model;
        params.action_id = action.id || false;
        // open the editor on the current view when it can be edited (add-ons
        // register the editors of other view types)
        let viewType = controller.view?.type;
        if (viewType === "search" || !viewEditorRegistry.contains(viewType)) {
            viewType = "form";
        }
        params.view_type = viewType;
        params.views = (action.views || []).map(([id, type]) => [id || false, type]);
    }
    browser.sessionStorage.setItem(PARAMS_KEY, JSON.stringify(params));
    return actionService.doAction(editorAction(params));
}

export class StudioSystray extends Component {
    static template = "expodo_studio.Systray";
    props = useProps();

    setup() {
        this.action = useService("action");
    }

    onClick() {
        if (this.action.currentController?.action?.tag === EDITOR_TAG) {
            return;
        }
        openStudio(this.env);
    }
}

registry.category("systray").add(
    "expodo_studio.systray",
    {
        Component: StudioSystray,
        isDisplayed: () => user.isSystem,
    },
    { sequence: 2 }
);
