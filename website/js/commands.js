import { $, el, api, run, prefill, showView, toast } from "./dom.js"
import { load, all, categories, search, fill } from "./catalog.js"
import { prefs, remember, toggleFavorite } from "./prefs.js"

export function confirmDialog(message) {
    const dlg = $("confirm")
    $("confirm-text").textContent = message
    dlg.returnValue = ""
    return new Promise((resolve) => {
        dlg.addEventListener("close", () => resolve(dlg.returnValue === "yes"), { once: true })
        dlg.showModal()
    })
}

export async function execute(cmd, values = {}) {
    const missing = cmd.fields.filter((f) => !f.optional && !(values[f.key] || "").trim())
    if (missing.length) return { ok: false, missing }
    if (cmd.risk === "destructive" && 
        !(await confirmDialog(`“${cmd.title}” changes or removes saved data. Run it?`))
    ) {
        return { ok: false }
    }

    remember(cmd.id)
    if (cmd.api) {
        const body = {}
        for (const [key, field] of Object.entries(cmd.api.body)) body[key] = (values[field] || "").trim() || null
        try {
            await api(cmd.api.path, { method: cmd.api.method || "POST", body: JSON.stringify(body) })
            toast(cmd.api.done || "Done.")
            document.dispatchEvent(new Event("nebula:refresh"))
        } catch (err) {
            toast(`Could not do that: ${err.message}`)
            return { ok: false }
        }
    } else {
        run(fill(cmd, values))
    }
    return { ok: true }
}

export function buildForm(cmd, { onDone } = {}) {
    const form = el("form", "cmd-form")
    const inputs = {}
    for (const f of cmd.fields) {
        const label = el("label", "cmd-field")
        label.append(el("span", "", f.label + (f.optional ? " (optional)" : "")))
        const input = el("input")
        input.type = "text"
        input.autocomplete = "off"
        input.placeholder = f.placeholder || ""
        input.required = !f.optional
        inputs[f.key] = input
        label.append(input)
        form.append(label)
    }
    const go = el("button", "btn primary", "Run")
    go.type = "submit"
    form.append(go)
    form.addEventListener("submit", async (event) => {
        event.preventDefault()
        const values = Object.fromEntries(Object.entries(inputs).map(([k, i]) => [k, i.value]))
        const result = await execute(cmd, values)
        if (result.ok && onDone) onDone()
    })
    return form
}

// -----------------------------------------------Commands View-----------------------------------------------
const view = { cat: "all", q: "", dev: false }

function row(cmd) {
    const li = el("li", "cmd")
    const body = el("div", "cmd-body")
    body.id = `cmd-body-${cmd.id}`
    body.hidden = true
    const head = el("button", "cmd-head")
    head.type = "button"
    head.setAttribute("aria-expanded", "false")
    head.setAttribute("aria-controls", body.id)
    const title = el("span", "", cmd.title)
    const tags = el("span")
    if (cmd.risk === "destructive") tags.append(el("span", "tag warn", "changes data"))
    else if (cmd.risk === "opens") tags.append(el("span", "tag", "opens something"))
    head.append(title, tags)

    let built = false
    head.addEventListener("click", () => {
        const open = head.getAttribute("aria-expanded") !== "true"
        head.setAttribute("aria-expanded", String(open))
        body.hidden = !open
        if (open && !built) { build(cmd, body); built = true }
    })
    li.append(head, body)
    return li
}

function build(cmd, body) {
    if (cmd.description) body.append(el("p", "cmd-desc", cmd.description))
    body.append(buildForm(cmd))
    if (cmd.examples.length) {
        const wrap = el("div", "cmd-examples")
        for (const example of cmd.examples.slice(0, 3)) {
            const b = el("button", "chip", example)
            b.type = "button"
            b.title = "Put this in the message box"
            b.addEventListener("click", () => { prefill(example); showView("chat") })
            wrap.append(b)
        }
        body.append(wrap)
    }
    const fav = ell("button", "btn ghost fav", prefs.favorites.includes(cmd.id) ? "★ Favourite" : "☆ Favourite")
    fav.type = "button"
    fav.setAttribute("aria-pressed", String(prefs.favorites.includes(cmd.id)))
    fav.addEventListener("click", () => {
        const on = toggleFavorite(cmd.id)
        fav.textContent = on ? "★ Favourite" : "☆ Favourite"
        fav.setAttribute("aria-pressed", String(on))
    })
    body.append(fav)
}

function render() {
    const list = $("cmd-list")
    list.replaceChildren()
    let items = view.q ? search(view.q, { dev: view.dev }) : all().filter((c) => view.dev || !c.dev)
    if (view.cat === "fav") items = items.filter((c) => prefs.favorites.includes(c.id))
    else if (view.cat !== "all") items = items.filter((c) => c.category === view.cat)

    $("cmd-count").textContent = `${items.length} command${items.length === 1 ? "" : "s"}`
    if (!items.length) {
        list.append(el("li", "muted", "Nothing matches. Try fewer words, or turn on Developer tools."))
        return
    }
    let last = null
    for (const cmd of items) {
        if (view.cat === "all" && !view.q && cmd.category !== last) {
            last = cmd.category
            const name = categories().find((c) => c.id === cmd.category)
            list.append(el("li", "cmd-group-title", name ? name.title : cmd.category))
        }
        list.append(row(cmd))
    }
}

function renderChips() {
    const box = $("cmd-cats")
    box.replaceChildren()
    const chips = [["all", "All"], ["fav", "★ Favourites"],
                   ...categories().filter((c) => view.dev || c.id !== "developer").map((c) => [c.id, c.title])]
    for (const [id, label] of chips) {
        const b = el("button", "chip", label)
        b.type = "button"
        b.setAttribute("aria-pressed", String(view.cat === id))
        if (view.cat === id) b.style.borderColor = "var(--accent)"
        b.addEventListener("click", () => { view.cat = id; renderChips(); render() })
        box.append(b)
    }
}

export async function initCommands() {
    try {
        await load()
    } catch (err) {
        $("cmd-count").textContent = `Could not load commands: ${err.message}`
        return
    }
    $("cmd-search").addEventListener("input", (e) => { view.q = e.target.value.trim(); render() })
    $("cmd-dev").addEventListener("change", (e) => {
        view.dev = e.target.checked
        if (!view.dev && view.cat === "developer") view.cat = "all"
        renderChips()
        render()
    })
    renderChips()
    render()
}