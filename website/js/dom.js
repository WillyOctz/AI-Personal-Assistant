export const $ = (id) => document.getElementById(id)

export function el(tag, className, text) {
    const node = document.createElement(tag)
    if (className) node.className = className
    if (text !== undefined && text !== null) node.textContent = text
    return node
}

export async function api(path, options = {}) {
    const res = await fetch(path, { headers: { "Content-Type": "application/json" }, ...options })
    let data = null
    try { data = await res.json() } catch (_) {}
    if (!res.ok) {
        const detail = data && data.detail
        throw new Error(typeof detail === "string" ? detail : "Request failed.")
    }

    return data
}

export const run = (command) =>
    document.dispatchEvent(new CustomEvent("nebula:run", { detail: { command } }))
export const prefill = (text) =>
    document.dispatchEvent(new CustomEvent("nebula:prefill", { detail: { text } }))
export const showView = (name) =>
    document.dispatchEvent(new CustomEvent("nebula:view", { detail: name }))

let toastTimer
export function toast(text) {
    const t = $("toast")
    t.textContent = text
    t.hidden = false
    clearTimeout(toastTimer)
    toastTimer = setTimeout(() => { t.hidden = true }, 3500)
}