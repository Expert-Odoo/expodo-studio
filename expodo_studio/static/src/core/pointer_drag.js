/**
 * Minimal pointer based drag and drop (mouse, pen and touch).
 *
 * Drop targets are plain elements with a ``data-es-drop`` attribute (and an
 * optional ``data-es-axis``: x, y or inside); the caller decides what to do
 * with the element under the pointer.
 */

const THRESHOLD = 5;

export function startPointerDrag(ev, { label, onStart, onMove, onDrop, onCancel }) {
    if (ev.button !== 0 || ev.target.closest("input, textarea, select, button")) {
        return;
    }
    const startX = ev.clientX;
    const startY = ev.clientY;
    let started = false;
    let ghost = null;

    const cleanup = () => {
        window.removeEventListener("pointermove", move, true);
        window.removeEventListener("pointerup", up, true);
        window.removeEventListener("keydown", keydown, true);
        document.body.classList.remove("o_es_dragging");
        ghost?.remove();
    };
    const move = (e) => {
        if (!started) {
            if (Math.abs(e.clientX - startX) + Math.abs(e.clientY - startY) < THRESHOLD) {
                return;
            }
            started = true;
            document.body.classList.add("o_es_dragging");
            ghost = document.createElement("div");
            ghost.className = "o_es_drag_ghost";
            ghost.textContent = label || "";
            document.body.appendChild(ghost);
            onStart?.();
        }
        e.preventDefault();
        ghost.style.left = `${e.clientX + 14}px`;
        ghost.style.top = `${e.clientY + 10}px`;
        onMove?.(e, dropTargetAt(e.clientX, e.clientY));
    };
    const up = (e) => {
        cleanup();
        if (!started) {
            return;
        }
        // the pointerup of a drag must not be seen as a click
        const stopClick = (c) => {
            c.stopPropagation();
            c.preventDefault();
        };
        window.addEventListener("click", stopClick, { capture: true, once: true });
        setTimeout(() => window.removeEventListener("click", stopClick, true), 0);
        onDrop?.(e, dropTargetAt(e.clientX, e.clientY));
    };
    const keydown = (e) => {
        if (e.key === "Escape") {
            cleanup();
            if (started) {
                onCancel?.();
            }
        }
    };
    window.addEventListener("pointermove", move, true);
    window.addEventListener("pointerup", up, true);
    window.addEventListener("keydown", keydown, true);
}

export function dropTargetAt(x, y) {
    const el = document.elementFromPoint(x, y)?.closest("[data-es-drop]");
    return el || null;
}

/** before / after / inside according to the pointer position in ``el``. */
export function dropPosition(el, x, y, axis = el.dataset.esAxis || "y") {
    if (axis === "inside") {
        return "inside";
    }
    const rect = el.getBoundingClientRect();
    if (axis === "x") {
        return x < rect.left + rect.width / 2 ? "before" : "after";
    }
    if (axis === "y3") {
        const offset = y - rect.top;
        if (offset < rect.height / 3) {
            return "before";
        }
        return offset > (rect.height * 2) / 3 ? "after" : "inside";
    }
    return y < rect.top + rect.height / 2 ? "before" : "after";
}
