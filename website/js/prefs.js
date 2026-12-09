import { $, api } from "./dom.js"

export const prefs = { theme: "system", text: 100, motion: "system", recent: [], favorites: [], panels: {} }
const dark = window.matchMedia("(prefers-color-scheme: dark)")
let timer

export const panelGet = (name) => prefs.panels[name] || {}
export function panelSet(name, patch) {
    prefs.panels = { ...prefs.panels, [name]: { ...panelGet(name), ...patch } }
    save()
}
export function panelsClear() {
    prefs.panels = {}
    save()
}

export function apply() {
    const root = document.documentElement
    root.dataset.theme = prefs.theme == "system" ? (dark.matches ? "dark" : "light") : prefs.theme
    root.style.setProperty("--text-scale", String(prefs.text / 100))
    root.dataset.motion = prefs.motion
}
dark.addEventListener("change", () => { if (prefs.theme === "system") apply() })

function save() {
    clearTimeout(timer)
    timer = setTimeout(() => {
        api("/ui/prefs", { method: "PUT", body: JSON.stringify(prefs) }).catch(() => {})
    }, 400)
}

export async function loadPrefs() {
    try { Object.assign(prefs, await api("/ui/prefs")) } catch (_) {}
    apply()
}

export function set(key, value) { prefs[key] = value; apply(); save() }
export function remember(id) {
    prefs.recent = [id, ...prefs.recent.filter((x) => x !== id)].slice(0, 8)
    save()
}

export function toggleFavorite(id) {
    prefs.favorites = prefs.favorites.includes(id)
        ? prefs.favorites.filter((x) => x !== id)
        : [id, ...prefs.favorites].slice(0, 30)
    save()
    return prefs.favorites.includes(id)
}

export function initPrefsDialog() {
    const dlg = $("prefs"), theme = $("pref-theme"), text = $("pref-text")
    const out = $("pref-text-out"), motion = $("pref-motion"), wide = $("pref-wide")
    theme.value = prefs.theme
    text.value = prefs.text
    out.textContent = `${prefs.text}%`
    motion.checked = prefs.motion === "reduce"
    $("open-prefs").addEventListener("click", () => dlg.showModal())
    $("pref-forget").addEventListener("click", () => {
        panelsClear()
        document.dispatchEvent(new Event("nebula:panelsreset"))
        toast("Remembered searches cleared.")
    })
    theme.addEventListener("change", () => set("theme", theme.value))
    text.addEventListener("input", () => { out.textContent = `${text.value}%`; set("text", Number(text.value)) })
    motion.addEventListener("change", () => set("motion", motion.checked ? "reduce" : "system"))
    const api_ = window.pywebview && window.pywebview.api
    wide.addEventListener("click", () => {
        const on = wide.getAttribute("aria-pressed") !== "true"
        wide.setAttribute("aria-pressed", String(on))
        wide.textContent = on ? "Compact window" : "Larger window"
        if (window.pywebview && window.pywebview.api) window.pywebview.api.set_size(on)
    })
    if (!api_) wide.hidden = true
}