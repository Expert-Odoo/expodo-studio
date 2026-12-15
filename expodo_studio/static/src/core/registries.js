import { registry } from "@web/core/registry";

/**
 * Extension points of Expodo Studio, used by the free module and open to
 * add-ons:
 *
 * - ``expodo_studio_view_editors``: view type => { label, Canvas, sequence }.
 *   The Canvas component receives the ``editor`` prop (see Editor).
 * - ``expodo_studio_field_types``: field type => { label, icon, sequence }.
 * - ``expodo_studio_toolbar``: extra buttons of the editor top bar
 *   { label, icon, sequence, isVisible(editor), onClick(editor) }.
 */
export const viewEditorRegistry = registry.category("expodo_studio_view_editors");
export const fieldTypeRegistry = registry.category("expodo_studio_field_types");
export const toolbarRegistry = registry.category("expodo_studio_toolbar");
