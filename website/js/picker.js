import { el } from "./dom.js"

export function decorateRow(row, item, index, total) {
    if (total > 1 && index < 9) {
        const n = el("span", "pick-num", String(index + 1))
        n.setAttribute("aria-hidden", "true")
        row.classList.add("has-num")
        row.append(n)
    }

    if (typeof item.conf === "number") {
        const m = document.createElement("meter")
        m.className = "pick-meter"
        m.min = 0
        m.max = 100
        m.value = Math.round(item.conf)
        m.setAttribute("aria-label", `${Math.round(item.conf)} percent match`)
        row.insertBefore(m, row.querySelector(".actions"))
    }
    if (item.tier === "risky" || item.tier === "protected") row.append(el("p", "pick-tag", "Needs typed approval"))
}

export function keyboardList(card) {
    const rows = [...card.querySelectorAll(".file-row")]
    if (rows.length < 2) return
    card.dataset.keys = "1"
    card.tabIndex = 0
    card.setAttribute("role", "group")
    card.setAttribute("aria-label", `${rows.length} results. Arrow keys move, Enter chooses, or press a number.`)
    let at = -1
    const mark = (i) => {
        at = (i + rows.length) % rows.length
        rows.forEach((r, n) => { r.classList.toggle("is-active", n === at); n === at ? r.setAttribute("aria-current", "true") : r.removeAttribute("aria-current") })
        rows[at].scrollIntoView({ block: "nearest" })
    }
    const choose = (i) => rows[i]?.querySelector(".btn.primary")?.click()
    card.addEventListener("keydown", (e) => {
        if (e.target !== card) return                     // let the buttons inside behave normally
        if (e.key === "ArrowDown") { e.preventDefault(); mark(at + 1) }
        else if (e.key === "ArrowUp") { e.preventDefault(); mark(at < 0 ? rows.length - 1 : at - 1) }
        else if (e.key === "Enter" && at >= 0) { e.preventDefault(); choose(at) }
        else if (/^[1-9]$/.test(e.key) && Number(e.key) <= rows.length) { e.preventDefault(); choose(Number(e.key) - 1) }
    })
}