import { $, el, run } from "./dom.js"
import { all, byId, search, load } from "./catalog.js"
import { prefs } from "./prefs.js"
import { buildForm, execute } from "./commands.js"

export function initPalette() {
    const dlg = $("palette"), input = $("palette-input"), list = $("palette-list"), formBox = $("palette-form")
    let items = [], at = 0, inForm = false

    const idle = () => {
        const pick = (ids) => ids.map(byId).filter(Boolean)
        const seen = new Set()
        const out = [...pick(prefs.favorites), ...pick(prefs.recent)].filter((c) => !seen.has(c.id) && seen.add(c.id))
        return (out.length ? out : all().filter((c) => !c.dev && c.curated)).slice(0, 8)
    }

    function render() {
        const q = input.value.trim()
        items = q ? search(q, { limit: 8 }) : idle()
        if (q) items.push({ synthetic: true, title: `Ask Nebula: “${q}”`, text: q })
        at = Math.min(at, items.length - 1)
        list.replaceChildren()
        items.forEach((cmd, i) => {
            const li = el("li")
            li.id = `pal-${i}`
            li.setAttribute("role", "option")
            li.setAttribute("aria-selected", String(i === at))
            li.append(el("span", "", cmd.title))
            if (!cmd.synthetic && cmd.risk === "destructive") li.append(el("span", "tag warn", "changes data"))
            li.addEventListener("click", () => { at = i; choose() })
            list.append(li)
        })
        input.setAttribute("aria-activedescendant", items.length ? `pal-${at}` : "")
    }

    function move(delta) {
        at = (at + delta + items.length) % items.length
        render()
        document.getElementById(`pal-${at}`)?.scrollIntoView({ block: "nearest" })
    }

    async function choose() {
        const cmd = items[at]
        if (!cmd) return
        if (cmd.synthetic) { dlg.close(); run(cmd.text); return }
        if (cmd.fields.length) { showForm(cmd); return }
        dlg.close()
        await execute(cmd)
    }

    function showForm(cmd) {
        inForm = true
        input.hidden = list.hidden = true
        formBox.hidden = false
        formBox.replaceChildren(el("h2", "", cmd.title), buildForm(cmd, { onDone: () => dlg.close() }))
        formBox.querySelector("input")?.focus()
    }

    function back() {
        inForm = false
        formBox.hidden = true
        input.hidden = list.hidden = false
        input.focus()
    }

    async function open() {
        try { await load() } catch (_) {} 
        if (!dlg.open) dlg.showModal()
        back()
        input.value = ""
        at = 0
        render()
    }

    input.addEventListener("input", () => { at = 0; render() })
    input.addEventListener("keydown", (e) => {
        if (e.key === "ArrowDown") { e.preventDefault(); move(1) }
        else if (e.key === "ArrowUp") { e.preventDefault(); move(-1) }
        else if (e.key === "Enter") { e.preventDefault(); choose() }
    })
    // esc goes back to the form instead of closing everything

    dlg.addEventListener("cancel", (e) => { if (inForm) { e.preventDefault(); back() } })
    document.addEventListener("keydown", (e) => {
        if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); open() }
    })
    $("open-palette").addEventListener("click", open)
    return { open }
}