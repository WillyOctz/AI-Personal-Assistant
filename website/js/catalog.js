import { api } from "./dom.js"

let data = null
const words = (s) => (s || "").toLowerCase().split(/[^a-z0-9]+/).filter(Boolean)

export async function load() {
    if (!data) data = await api("/commands")
    return data
}

export const all = () => (data ? data.commands : [])
export const categories = () => (data ? data.categories : [])
export const byId = (id) => all().find((c) => c.id === id)

function tokenScore(tok, text) {
    const w = words(text)
    if (w.includes(tok)) return 1
    if (w.some((x) => x.startsWith(tok))) return 0.8
    if (tok.length >= 3 && (text || "").toLowerCase().includes(tok)) return 0.5
    return 0
}

export function score(cmd, query) {
    const toks = words(query)
    if (!toks.length) return 0
    let total = 0
    for (const t of toks) {
        const s = Math.max(
            3 * tokenScore(t, cmd.title),
            2 * tokenScore(t, cmd.id),
            1.5 * tokenScore(t, cmd.examples.join(" ")),
            tokenScore(t, cmd.description),
            0.8 * tokenScore(t, cmd.category)
        )
        if (s === 0) return 0
        total += s
    }
    return total
} 

export function search(query, { dev = false, limit = 60 } = {}) {
    return all()
        .filter((c) => dev || !c.dev)
        .map((c) => [score(c, query), c])
        .filter(([s]) => s > 0)
        .sort((a, b) => b[0] - a[0])
        .slice(0, limit)
        .map(([, c]) => c)
}

export const fill = (cmd, values) => cmd.template.replace(/\{(\w+)\}/g, (_, k) => (values[k] || "").trim()).replace(/\s+/g, " ").trim()