import { $, el, api } from "./dom.js"
import { panelGet, panelSet } from "./prefs.js"

let ask = async () => null
const run = async (out, command, after) => {
    const r = await ask(out, command);
    if (after) after(r); return r
}

function quick(boxId, items, out, after) {
    for (const [label, command] of items) {
        const b = el("button", "chip", label)
        b.type = "button"
        b.addEventListener("click", () => run(out, command, after))
        $(boxId).append(b)
    }
}

function row(title, sub, buttons) {
    const li = el("li", "rem-item")
    const main = el("div", "rem-main")
    main.append(el("span", "rem-text", title), el("small", "muted", sub))
    li.append(main)
    if (buttons.length) {
        const actions = el("div", "row")
        for (const b of buttons) actions.append(b)
        li.append(actions)
    }
    return li
}

function button(label, aria, kind, onClick, disabled = false) {
    const b = el("button", `btn ${kind}`, label)
    b.type = "button"
    b.disabled = disabled
    b.setAttribute("aria-label", aria)
    b.addEventListener("click", onClick)
    return b
}


// -----------------------------------------------------------Files-------------------------------------
function initFiles() {
    const form = $("files-form"), q = $("files-q"), out = $("files-results")
    const mem = panelGet("files")
    if (mem.q) q.value = mem.q
    form.querySelectorAll("input[name=files-mode]").forEach((r) => { r.checked = r.value === (mem.mode || "name") })
    $("files-explain").checked = Boolean(mem.explain)
    const saveMode = () => panelSet("files", {
        mode: form.querySelector("input[name=files-mode]:checked").value, explain: $("files-explain").checked })
    form.querySelectorAll("input[name=files-mode], #files-explain").forEach((i) => i.addEventListener("change", saveMode))
    document.addEventListener("nebula:panelsreset", () => { $("fp-goal-input").value = ""; $("apps-q").value = "" })
    document.addEventListener("nebula:viewchanged", (e) => { if (e.detail === "files") q.select() })
    form.addEventListener("submit", (e) => {
        e.preventDefault()
        const text = q.value.trim().replace(/\s+/g, " ")
        if (!text) return
        panelSet("files", { q: text })
        if (text.split(" ").length > 8) {
            out.replaceChildren(el("p", "muted", "Please use 8 words or fewer so I can understand it."))
            return
        }
        const mode = form.querySelector("input[name=files-mode]:checked").value
        const command = $("files-explain").checked ? `find doc ${text}`
            : mode === "content" ? `where did i write about ${text}`
            : `where is my ${text}`
        ask(out, command)
    })
    q.addEventListener("keydown", (e) => {
        if (e.key !== "ArrowDown") return
        const card = out.querySelector(".card[data-keys]")
        if (card) { e.preventDefault(); card.focus() }
    })
    quick("files-quick", [["Projects", "show projects"], ["Pinned places", "show pins"],
        ["Index common folders", "index common folders"], ["Rescan files", "rescan files"],
        ["Index status", "index status"]], out)
}

// ----------------------------------------Focus---------------------------------------------------
let startedAt = null

function elapsed() {
    if (!startedAt) return ""
    const mins = Math.max(0, Math.round((Date.now() - startedAt.getTime()) / 60000))
    const hh = String(startedAt.getHours()).padStart(2, "0"), mm = String(startedAt.getMinutes()).padStart(2, "0")
    return `since ${hh}:${mm} · ${mins} min`
}

function renderFocus(st, goal, sessions) {
    const active = Boolean(st && st.active)
    startedAt = active && st.started_at ? new Date(st.started_at.replace(" ", "T")) : null
    $("fp-status").textContent = active ? `Focusing on: ${st.task || "untitled task"}` : "Not focusing."
    $("fp-since").hidden = !active
    $("fp-since").textContent = elapsed()
    $("fp-notes").textContent = active ? `Notes this session: ${(st.notes || []).length}` : ""
    $("fp-start-form").hidden = active
    $("fp-stop").hidden = !active
    $("fp-note-form").hidden = !active

    const hasGoal = Boolean(goal && goal.goal)
    const hasProgress = hasGoal && typeof goal.progress === "number"
    $("fp-goal").hidden = !hasGoal
    $("fp-goal").textContent = hasGoal
        ? (hasProgress ? `Goal: ${goal.goal} · today ${goal.today_focus} (${goal.progress}%)` : `Goal: ${goal.goal}`) : ""
    $("fp-progress").hidden = !hasProgress
    if (hasProgress) $("fp-fill").style.width = `${Math.max(0, Math.min(100, goal.progress))}%`

    const list = $("fp-sessions")
    list.replaceChildren()
    if (!sessions.length) { list.append(el("li", "muted", "No completed focus sessions yet.")); return }
    for (const s of sessions.slice().reverse()) {
        list.append(row(s.task, `${s.duration} · ${(s.notes || []).length} note(s) · ${String(s.started_at).slice(0, 16)}`, []))
    }
}

async function refreshFocus() {
    try {
        const [st, goal, sess] = await Promise.all([
            api("/focus/status"), api("/focus/goal-progress"), api("/focus/sessions?limit=5")
        ])
        renderFocus(st, goal, sess.sessions || [])
    } catch (_) {
        $("fp-status").textContent = "Focus status is unavailable."
    }
}

function initFocus() {
    const out = $("focus-results")
    const mem = panelGet("focus")
    if (mem.goal) $("fp-goal-input").value = mem.goal
    $("fp-start-form").addEventListener("submit", (e) => {
        e.preventDefault()
        const task = $("focus-task-input").value.trim()
        if (task) panelSet("focus", { task })
        $("focus-task-input").value = ""
        run(out, task ? `focus on ${task}` : "start focus", refreshFocus)
    })
    $("fp-stop").addEventListener("click", () => run(out, "stop focus", refreshFocus))
    $("fp-note-form").addEventListener("submit", (e) => {
        e.preventDefault()
        const note = $("fp-note").value.trim()
        $("fp-note").value = ""
        if (note) run(out, `focus note ${note}`, refreshFocus)
    })
    $("fp-goal-form").addEventListener("submit", (e) => {
        e.preventDefault()
        const goal = $("fp-goal-input").value.trim()
        $("fp-goal-input").value = ""
        if (goal) { panelSet("focus", { goal }); run(out, `set focus goal ${goal}`, refreshFocus) }
    })
    quick("focus-quick", [["Today's focus", "today focus stats"], ["This week", "weekly focus stats"],
        ["Streak", "focus streak"], ["Dashboard", "focus dashboard"]], out, refreshFocus)
    setInterval(() => { if (!$("view-focus").hidden && startedAt) $("fp-since").textContent = elapsed() }, 30000)
}

// ---------------------------------------------------Apps---------------------------------------------
async function refreshApps() {
    const out = $("apps-results")
    const safe = (p, fallback) => p.catch(() => fallback)
    try {
        const [apps, sites, auto, recent, startup] = await Promise.all([
            api("/apps"), api("/websites"), api("/automation/status"),
            safe(api("/apps/recent"), { recent: [] }),
            safe(api("/startup/status"), { apps: [], windows_autostart: false, delay: 20, launching_enabled: false }),
        ])
        const appsOn = auto.apps.launching_enabled, sitesOn = auto.websites.opening_enabled
        $("apps-status").textContent =
            `App launching ${appsOn ? "on" : "off"} · website opening ${sitesOn ? "on" : "off"} · ` +
            `${apps.apps.length} apps · ${sites.websites.length} websites`

        const sline = $("apps-startup")
        if (sline) sline.textContent = startup.windows_autostart
            ? `Nebula starts with Windows. Startup apps launch ${startup.delay}s later${startup.launching_enabled ? "" : " (but app launching is off)"}.`
            : "Nebula does not start with Windows yet."
        const st = $("startup-toggle")
        if (st) {
            st.textContent = startup.windows_autostart ? "Stop starting with Windows" : "Start Nebula with Windows"
            st.onclick = () => run(out, startup.windows_autostart ? "disable start with windows" : "start with windows", refreshApps)
        }

        const toggles = $("apps-toggles")
        toggles.replaceChildren()
        for (const [label, command] of [
            [appsOn ? "Turn app launching off" : "Turn app launching on", appsOn ? "disable app launching" : "enable app launching"],
            [sitesOn ? "Turn website opening off" : "Turn website opening on", sitesOn ? "disable website opening" : "enable website opening"],
        ]) {
            const b = el("button", "chip", label)
            b.type = "button"
            b.addEventListener("click", () => run(out, command, refreshApps))
            toggles.append(b)
        }

        const rl = $("recent-list")
        rl.replaceChildren()
        if (!recent.recent.length) rl.append(el("li", "muted", "Nothing opened through me yet."))
        for (const r of recent.recent) {
            const note = r.registered ? "Already in your apps"
                : r.can_register ? `Opened ${r.when}` : "Not added automatically (protected location)"
            const btns = !r.registered && r.can_register
                ? [button("Add to my apps", `Add ${r.name} to my apps`, "primary", () => run(out, `add recent app ${r.name}`, refreshApps))]
                : []
            rl.append(row(r.name, note, btns))
        }

        const list = $("apps-list")
        list.replaceChildren()
        if (!apps.apps.length) list.append(el("li", "muted", "None yet. Try “Scan this PC”, or type: add app chrome"))
        for (const a of apps.apps) {
            const btns = a.allowed
                ? [button("Open", `Open ${a.name}`, "primary", () => run(out, `open ${a.name}`, refreshApps))]
                : [button("Allow", `Allow launching ${a.name}`, "danger", () => run(out, `allow app ${a.name}`, refreshApps))]

            const cb = el("input")                                   // start automatically box
            cb.type = "checkbox"
            cb.checked = startup.apps.includes(a.name)
            cb.disabled = !a.allowed                                
            const label = el("label", "check")
            label.append(cb, document.createTextNode(" Start automatically"))
            cb.addEventListener("change", () =>
                run(out, `${cb.checked ? "startup app add" : "startup app remove"} ${a.name}`, refreshApps))
            btns.unshift(label)

            list.append(row(a.name, a.allowed ? "Launch allowed" : "Not allowed yet", btns))
        }

        const sl = $("sites-list")
        sl.replaceChildren()
        if (!sites.websites.length) sl.append(el("li", "muted", "None yet."))
        for (const w of sites.websites) {
            const btns = w.allowed
                ? [button("Open", `Open ${w.name}`, "primary", () => run(out, `open website ${w.name}`, refreshApps))]
                : [button("Allow", `Allow opening ${w.name}`, "danger", () => run(out, `allow website ${w.name}`, refreshApps))]
            sl.append(row(w.name, w.url, btns))
        }
    } catch (err) {
        console.error("refreshApps failed", err)                     
        $("apps-status").textContent = "Apps are unavailable."
    }
}

function initApps() {
    const out = $("apps-results")
    const mem = panelGet("apps")
    if (mem.q) $("apps-q").value = mem.q
    $("apps-form").addEventListener("submit", (e) => {
        e.preventDefault()
        const text = $("apps-q").value.trim()
        if (text) run(out, `open ${text}`, refreshApps)
    })
    $("startup-run").addEventListener("click", () => run($("apps-results"), "run startup apps", refreshApps))
    quick("apps-quick", [["Scan this PC", "scan apps"], ["Re-read Windows apps", "refresh app list"],
        ["Check apps", "check apps"], ["Search status", "app search status"]], out, refreshApps)
}

// ---------------------------------------------------------------------------------------------
export function initPanels({ askInto }) {
    ask = askInto
    initFiles()
    initFocus()
    initApps()
    document.addEventListener("nebula:viewchanged", (e) => {
        if (e.detail === "focus") refreshFocus()
        if (e.detail === "apps") refreshApps()
    })
}