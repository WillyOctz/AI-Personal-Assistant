import { $, el, api, toast } from "./dom.js"

const state = { items: [], last: 0, unread: 0 }

function badge() {
    const b = $("notice-badge")
    b.hidden = state.unread === 0
    b.textContent = String(Math.min(state.unread, 99))
    $("open-notices").setAttribute("aria-label", state.unread ? `Notices, ${state.unread} unread` : "Notices")
}

export function addNotice(n, { live }) {
    if (!n.id || n.id <= state.last) return false
    state.last = n.id
    state.items.unshift(n)
    state.items.length = Math.min(state.items.length, 50)
    state.unread++
    badge()
    const text = String((n.data && n.data.text) || "").split("\n")[0].slice(0, 140)
    if (live && !document.hidden && document.hasFocus() && text) toast(text)
    return true
}

function showStrip(count) {
    $("notice-strip-title").textContent = count === 1 ? "1 notice while you were away" : `${count} notices while you were away`
    $("notice-strip").hidden = false
}

export async function catchUp() {
    let r
    try { r = await api(`/notices?since=${state.last}`) } catch (_) { return }
    let fresh = 0
    for (const n of r.items || []) if (addNotice(n, { live: false })) fresh++
    if (fresh) showStrip(state.unread)
}

function renderList() {
    const list = $("notice-list")
    list.replaceChildren()
    if (!state.items.length) { list .append(el("li", "muted", "Nothing new.")); return }
    for (const n of state.items) {
        const li = el("li", "notice-item")
        const when = new Date(n.ts * 1000)
        li.append(el("small", "muted", when.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })))
        li.append(el("p", "notice-text", String((n.data && n.data.text) || "")))
        const row = el("div", "actions")
        for (const a of (n.data && n.data.actions) || []) {
            if (!a || !a.label) continue
            const b = el("button", `btn ${a.style || "default"}`, a.label)
            b.type = "button"
            b.addEventListener("click", () => {
                $("notices").close()
                if (a.type === "view") document.dispatchEvent(new CustomEvent("nebula:view", { detail: a.value }))
                else if (a.command) document.dispatchEvent(new CustomEvent("nebula:run", { detail: { command: a.command } }))
            })
            row.append(b)
        }
        if (row.children.length) li.append(row)
        list.append(li)
    }
}

function open() {
    renderList()
    state.unread = 0
    badge()
    $("notice-strip").hidden = true
    if (!$("notices").open) $("notices").showModal()
}

function reportAttention() {
    api("/ui/attention", { method: "POST", body: JSON.stringify({ visible: !document.hidden, focused: document.hasFocus() }) })
        .catch(() => {})
}

export function initNotices() {
    $("open-notices").addEventListener("click", open)
    $("notice-review").addEventListener("click", open)
    $("notice-dismiss").addEventListener("click", () => { $("notice-strip").hidden = true })
    $("notices-close").addEventListener("click", () => $("notices").close())
    $("notices-clear").addEventListener("click", async () => {
        try { await api("/notices", { method: "DELETE" }) } catch (_) {}
        state.items = []
        renderList()
    })
    document.addEventListener("visibilitychange", () => { reportAttention(); if (!document.hidden) catchUp() })
    window.addEventListener("focus", () => { reportAttention(); catchUp() })
    window.addEventListener("blur", reportAttention)
    reportAttention()
    return catchUp()
}