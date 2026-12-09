import { el } from "./dom.js"

const MAX = 5
const last = new WeakMap()
const STALE = /^(yes|no|use found app |open found path )/i

export function remember(container, command, node) { last.set(container ,{ command, node, at: new Date() }) }

function detailsFor(container) {
    if (container._history) return container._history
    const d = el("details", "history")
    d.hidden = true
    const list = el("ol", "history-list")
    list.dataset.for = container.id
    const clear = el("button", "btn ghost", "Clear history")
    clear.type = "button"
    clear.addEventListener("click", () => { list.replaceChildren(); d.hidden = true })
    d.append(el("summary", "", "Previous results"), list, clear)
    container.after(d)
    container._history = d
    return d
}

export function archive(container, rerun) {
    const cur = last.get(container)
    last.delete(container)
    if (!cur || !cur.node.isConnected) return
    const d = detailsFor(container)
    const list = d.querySelector("ol")
    cur.node.querySelectorAll(".btn").forEach((b) => {
        if (STALE.test(b.dataset.command || "")) {
            b.disabled = true
            b.title = "Expired"
            b.setAttribute("aria-label", `${b.textContent} (expired)`)
        }
    })
    const li = el("li", "history-item")
    const head = el("div", "history-head")
    const time = cur.at.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
    head.append(el("small", "muted", `${cur.command} · ${time}`))
    const again = el("button", "btn ghost", "Run again")
    again.type = "button"
    again.setAttribute("aria-label", `Run again: ${cur.command}`)
    again.addEventListener("click", () => rerun(cur.command))
    head.append(again)
    li.append(head, cur.node)
    list.prepend(li)
    while (list.children.length > MAX) list.lastChild.remove()
    d.querySelector("summary").textContent = `Previous results (${list.children.length})`
    d.hidden = false
}