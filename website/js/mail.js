import { $, el, api, toast } from "./dom.js"
import { panelGet, panelSet } from "./prefs.js"

let last = null

function render(s) {
    last = s
    const connected = Boolen(s.connected)
    $("mail-form").hidden = connected
    $("mail-actions").hidden = !connected
    const checked = s.checked_at ? new Date(s.checked_at * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : "not yet"
    $("mail-status").textContent = !connected ? "Not connected."
        : s.error ? `${s.address}: ${s.error}`
        : `${s.address} · last checked ${checked} · ${s.unread} unread in the last 24 hours`
    
    const list = $("mail-list")
    list.replaceChildren()
    if (!connected) return
    const items = (s.items || []).filter((i) => !$("mail-unread").checked || i.unread)
    if (!items.length) list.append(el("li", "muted", "Nothing to show."))
    
    for (const i of items) {
        const li = el("li", "rem-item")
        const main = el("div", "rem-main")
        main.append(el("span", "rem-text", i.subject), el("small", "muted", `${i.from} · ${i.when}${i.unread ? " · unread" : ""}`))
        li.append(main)
        list.append(li)
    }
}

export async function refreshMail() {
    try { render(await api("/mail/status")) } catch (_) { $("mail-status").textContent = "Mail is unavailable." }
}

export function initMail() {
    $("mail-unread").checked = Boolean(panelGet("mail").unread_only)
    $("mail-unread").addEventListener("change", () => { panelSet("mail", { unread_only: $("mail-unread").checked }); if (last) render(last) })
    $("mail-form").addEventListener("submit", async (e) => {
        e.preventDefault()
        $("mail-status").textContent = "Connecting..."
        try {
            await api("/mail/connect", { method: "POST", body: JSON.stringify({
                address: $("mail-address").value, app_password: $("mail-password").value
            })})
            await api("/mail/check", { method: "POST" })
            toast("Mail connected.")
        } catch (err) {
            $("mail-status").textContent = err.message
        } finally {
            $("mail-password").value = ""
        }
        refreshMail()
    })
    $("mail-check").addEventListener("click", async () => {
        $("mail-status").textContent = "Checking…"
        try { render(await api("/mail/check", { method: "POST" })) } catch (_) { refreshMail() }
    })
    $("mail-disconnect").addEventListener("click", async () => {
        await api("/mail/disconnect", { method: "POST" }).catch(() => {})
        refreshMail()
    })
}