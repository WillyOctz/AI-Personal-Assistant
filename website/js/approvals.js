import { $, el, api } from "./dom.js"

let answer = async () => {}
let shown = ""

export function initApprovals({ answer: fn }) { answer = fn }

export async function refreshPending() {
    let data
    try { data = await api("/pending") } catch (_) { return }
    render(data.items || [])
}

function render(items) {
    const box = $("approval")
    const first = items[0]
    if (!first) { box.hidden = true; shown = ""; return }

    $("approval-title").textContent = first.title
    $("approval-detail").textContent = first.detail || ""
    const bits = []
    if (typeof first.expires_in === "number" && first.expires_in > 0) {
        bits.push(`offer expires in ${Math.max(1, Math.round(first.expires_in / 60))} min`)
    }

    if (items.length > 1) bits.push(`${items.length - 1} more waiting after this one`)
    $("approval-more").textContent = bits.join(" · ")

    const row = $("approval-actions")
    row.replaceChildren()
    for (const a of first.actions) {
        const b = el("button", `btn ${a.style || "default"}`, a.label)
        b.type = "button"
        b.setAttribute("aria-describedby", "approval-title")
        b.addEventListener("click", async () => {
            row.querySelectorAll("button").forEach((x) => { x.disabled = true })
            await answer(a.command)
        })
        row.append(b)
    }

    box.hidden = false
    const key = `${first.key}|${first.title}`
    if (key !== shown) {
        shown = key
        $("approval-live").textContent = `Waiting for your approval: ${first.title}`
    }
}