import { browser } from "@web/core/browser/browser";

/**
 * Focus the last option input of a list once the new option is rendered.
 * Owl 3 renders the dialog body with the dialog, so the component that adds
 * the option is not patched: wait for the input to appear instead.
 *
 * @param {() => HTMLElement | null} getContainer
 * @param {number} count number of options expected
 */
export function focusLastOption(getContainer, count) {
    let tries = 0;
    const tryFocus = () => {
        const inputs = getContainer()?.querySelectorAll(".o_es_option_label") || [];
        if (inputs.length >= count) {
            inputs[inputs.length - 1].focus();
        } else if (tries++ < 20) {
            browser.requestAnimationFrame(tryFocus);
        }
    };
    browser.requestAnimationFrame(tryFocus);
}
