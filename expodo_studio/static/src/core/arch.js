/**
 * Helpers to work with view archs in the editor.
 *
 * Every node keeps its ``path``: the list of element child indexes from the
 * root of the combined arch. The server resolves the same path on its own
 * combined arch to build the inheritance xpath.
 */

export function parseArch(archString) {
    const doc = new DOMParser().parseFromString(archString, "text/xml");
    return toNode(doc.documentElement, [], null);
}

function toNode(el, path, parent) {
    const attrs = {};
    for (const attr of el.attributes) {
        attrs[attr.name] = attr.value;
    }
    const node = {
        tag: el.tagName,
        attrs,
        path,
        key: path.length ? path.join(".") : "root",
        parent,
        children: [],
    };
    let index = 0;
    for (const child of el.children) {
        node.children.push(toNode(child, [...path, index], node));
        index++;
    }
    return node;
}

export function isTrue(value) {
    return ["1", "true", "True"].includes((value || "").trim());
}

export function isFalse(value) {
    return !value || ["0", "false", "False"].includes(value.trim());
}

/** A boolean attribute that holds a condition (domain like expression). */
export function isExpression(value) {
    return !isTrue(value) && !isFalse(value);
}

export function walk(node, callback) {
    callback(node);
    for (const child of node.children) {
        walk(child, callback);
    }
}

export function findNode(root, predicate) {
    let found = null;
    walk(root, (node) => {
        if (!found && predicate(node)) {
            found = node;
        }
    });
    return found;
}

export function fieldNamesInArch(root) {
    const names = new Set();
    walk(root, (node) => {
        if (node.tag === "field" && node.attrs.name && !hasFieldAncestor(node)) {
            names.add(node.attrs.name);
        }
    });
    return names;
}

export function hasFieldAncestor(node) {
    let parent = node.parent;
    while (parent) {
        if (parent.tag === "field") {
            return true;
        }
        parent = parent.parent;
    }
    return false;
}

export function isAncestor(ancestor, node) {
    let parent = node.parent;
    while (parent) {
        if (parent === ancestor) {
            return true;
        }
        parent = parent.parent;
    }
    return false;
}
