import { $, el, api, toast } from "./dom.js"
import { panelGet, panelSet } from "./prefs.js"

let last = null
const TAGS = { vip: "always notify", mute: "muted" }
const post = (path, body) => api(path, { method: "POST", body: JSON.stringify(body) })

function rowFor(i, write) {
    const li = el("li", "rem-item mail-item")
    const main = el("div", "rem-main")
    main.append(el("span", "rem-text", i.subject),
        el("small", "muted", `${i.from} · ${i.when}${i.unread ? " · unread" : ""}${i.rule ? " · " + TAGS[i.rule] : ""}`))
    const acts = el("div", "actions")
    const add = (label, aria, fn) => {
        const b = el("button", "btn ghost", label)
        b.type = "button"
        b.setAttribute("aria-label", `${aria}: ${i.subject}`)
        b.addEventListener("click", async () => {
            b.disabled = true
            try { await fn() } catch (err) { toast(err.message) } finally { b.disabled = false }
        })
        acts.append(b)
    }
    add("Open in Gmail", "Open in Gmail", () => post("/mail/open", { key: i.key }))
    if (write && i.unread) add("Mark read", "Mark as read", async () => { await post("/mail/mark-read", { key: i.key }); refreshMail() })
    if (i.rule !== "vip") add("Always notify", "Always notify for this sender", async () => {
        await post("/mail/rule-from", { key: i.key, action: "vip" }); toast("Rule added."); refreshMail(); refreshRules()
    })
    if (i.rule !== "mute") add("Mute", "Mute this sender", async () => {
        await post("/mail/rule-from", { key: i.key, action: "mute" }); toast("Rule added."); refreshMail(); refreshRules()
    })
    li.append(main, acts)
    return li
}

function render(s) {
    last = s
    const connected = Boolean(s.connected)
    $("mail-form").hidden = connected
    $("mail-actions").hidden = !connected
    $("mail-rules-box").hidden = !connected
    const checked = s.checked_at ? new Date(s.checked_at * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : "not yet"
    $("mail-status").textContent = !connected ? "Not connected."
        : s.error ? `${s.address}: ${s.error}`
        : `${s.address} · last checked ${checked} · ${s.unread} unread in the last 24 hours`
    const list = $("mail-list")
    list.replaceChildren()
    if (!connected) return
    const items = (s.items || []).filter((i) => !$("mail-unread").checked || i.unread)
    if (!items.length) list.append(el("li", "muted", "Nothing to show."))
    for (const i of items) list.append(rowFor(i, s.write))
}

export async function refreshMail() {
    try { render(await api("/mail/status")) } catch (_) { $("mail-status").textContent = "Mail is unavailable." }
}

async function refreshRules() {
    try {
        const r = await api("/mail/rules")
        $("mail-default").checked = r.default
        const ol = $("mail-rules")
        ol.replaceChildren()
        if (!r.rules.length) ol.append(el("li", "muted", "No rules: everything notifies."))
        for (const rule of r.rules) {
            const li = el("li", "history-head")
            li.append(el("span", "", `${rule.n}. ${rule.text}`))
            const b = el("button", "btn ghost", "Remove")
            b.type = "button"
            b.setAttribute("aria-label", `Remove rule ${rule.n}`)
            b.addEventListener("click", async () => {
                try { await api(`/mail/rules/${rule.n}`, { method: "DELETE" }) } catch (err) { toast(err.message) }
                refreshRules(); refreshMail()
            })
            li.append(b)
            ol.append(li)
        }
    } catch (_) {}
}

export function initMail() {
    $("mail-unread").checked = Boolean(panelGet("mail").unread_only)
    $("mail-unread").addEventListener("change", () => { panelSet("mail", { unread_only: $("mail-unread").checked }); if (last) render(last) })
    $("mail-form").addEventListener("submit", async (e) => {
        e.preventDefault()
        $("mail-status").textContent = "Connecting…"
        try {
            await post("/mail/connect", { address: $("mail-address").value, app_password: $("mail-password").value })
            await api("/mail/check", { method: "POST" })
            toast("Mail connected.")
        } catch (err) {
            $("mail-status").textContent = err.message
        } finally {
            $("mail-password").value = ""
        }
        refreshMail(); refreshRules()
    })
    $("mail-check").addEventListener("click", async () => {
        $("mail-status").textContent = "Checking…"
        try { render(await api("/mail/check", { method: "POST" })) } catch (_) { refreshMail() }
    })
    $("mail-disconnect").addEventListener("click", async () => {
        await api("/mail/disconnect", { method: "POST" }).catch(() => {})
        refreshMail()
    })
    $("mail-default").addEventListener("change", () => post("/mail/default", { on: $("mail-default").checked }).catch((e) => toast(e.message)))
    $("mail-rule-form").addEventListener("submit", async (e) => {
        e.preventDefault()
        try {
            await post("/mail/rules", { action: $("mail-rule-action").value, field: $("mail-rule-field").value,
                                        value: $("mail-rule-value").value })
            $("mail-rule-value").value = ""
            refreshRules(); refreshMail()
        } catch (err) { toast(err.message) }
    })
    document.addEventListener("nebula:mail", refreshMail)
    document.addEventListener("nebula:viewchanged", (e) => {
        if (e.detail === "mail") { refreshMail(); refreshRules(); $(last && last.connected ? "mail-check" : "mail-address").focus() }
    })
}