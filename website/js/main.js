import { $, el, api, toast } from "./dom.js"
import { loadPrefs, initPrefsDialog } from "./prefs.js"
import { initPalette } from "./palette.js"
import { initCommands } from "./commands.js"
import { decorateRow, keyboardList } from "./picker.js"
import { initPanels } from "./panels.js"
import { initApprovals, refreshPending } from "./approvals.js"
import { initNotices, addNotice } from "./notices.js"
import { archive, remember } from "./history.js"
import { initMail } from "./mail.js"

const messagesEl = $("messages")
const form = $("chat-form")
const input = $("message-input")
const sendButton = $("send-button")
const statusEl = $("status")
const orb = $("orb")
const todayPanel = $("today")
const todayToggle = $("today-toggle")
const todaySummary = $("today-summary")
const focusLine = $("focus-line")
const goalLine = $("goal-line")
const goalProgress = $("goal-progress")
const goalFill = $("goal-fill")
const focusStart = $("focus-start")
const focusStop = $("focus-stop")
const noteForm = $("note-form")
const noteInput = $("note-input")
const reminderListEl = $("reminder-list")
const reminderForm = $("reminder-form")
const reminderText = $("reminder-text")
const reminderDue = $("reminder-due")
const launchBlock = $("launch-block")
const launchChips = $("launch-chips")
const activityBlock = $("activity-block")
const activityList = $("activity-list")

const CONFIRM_ACTIONS = [
    { label: "Yes", type: "command", command: "yes", style: "primary" },
    { label: "No", type: "command", command: "no", style: "ghost" },
]

let busy = false
const sent = []
let sentIndex = 0

/* -----------------------Helper------------------------ */
function setStatus(text, state) {
    statusEl.textContent = text
    if (state) orb.dataset.state = state
}

function resizeComposer() {
    input.style.height = "auto"
    input.style.height = `${Math.min(input.scrollHeight, 140)}px`
}

function scrollDown() {
    messagesEl.scrollTop = messagesEl.scrollHeight
}

function flash(button, text) {
    const old = button.textContent
    button.textContent = text
    setTimeout(() => { button.textContent = old }, 1200)
}


/* --------------------------------MESSAGES--------------------------*/
function addUser(text) {
    const m = el("article", "msg user")
    m.appendChild(el("p", "bubble", text))
    messagesEl.appendChild(m)
    scrollDown()
    return m
}

function addAssistantText(text) {
    const m = el("article", "msg assistant")
    m.appendChild(el("p", "bubble", text))
    messagesEl.appendChild(m)
    scrollDown()
    return m
}

function addTyping() {
    const m = el("article", "msg assistant typing")
    const bubble = el("p", "bubble")
    for (let i = 0; i < 3; i++) bubble.appendChild(el("span", "dot"))
    m.appendChild(bubble)
    messagesEl.appendChild(m)
    scrollDown()
    return m
}


/* -----------------------------------ACTION BUTTONS------------------------------- */
function renderActions(actions) {
    const row = el("div", "actions")

    for (const a of actions) {
        const b = el("button", `btn ${a.style || "default"}`, a.label)
        b.type = "button"
        b.dataset.command = a.command || ""
        b.addEventListener("click", () => runAction(a, b, row))
        row.appendChild(b)
    }

    return row
}

async function runAction(a, button, row) {
    if (a.type === "view") { showView(a.value); return }
    if (a.type === "copy") {
        try {
            await navigator.clipboard.writeText(a.value || "")
            flash(button, "Copied")
        } catch (_) {
            flash(button, "Can't copy")
        }
        return
    }

    if (a.type === "prefill") {
        input.value = a.value || ""
        resizeComposer()
        if (row.closest(".panel-results")) showView("chat")
        input.focus()
        return
    }

    if (a.type === "api") {
        const fn = window.pywebview && window.pywebview.api && window.pywebview.api[a.value]

        if (fn) fn()
        else flash(button, "Desktop only")

        return
    }

    const panel = row.closest(".panel-results") || document.getElementById(row.closest(".history-list")?.dataset.for || "")
    if (panel) {
        row.querySelectorAll("button").forEach((b) => { b.disabled = true })
        askInto(panel, a.command)
        return
    }

    if (busy) return

    if (a.command === "yes" || a.command === "no") {
        row.classList.add("answered")
        row.querySelectorAll("button").forEach((b) => { b.disabled = true })
    }

    send(a.command)
}

/* -------------------------------------CARD RENDERERS---------------------------- */
const VIEWS = ["chat", "files", "mail", "focus", "apps", "commands"]
const MAIN_FOCUS = { chat: "message-input", files: "files-q", focus: "focus-task-input", apps: "apps-q", commands: "cmd-search", mail: "mail-address" }
let currentView = "chat"
let palette = null

function focusMain() { const n = $(MAIN_FOCUS[currentView]); if (n) n.focus() }

function progressBar(percent) {
    const bar = el("div", "progress")
    const fill = document.createElement("span")
    fill.style.width = `${Math.max(0, Math.min(100, percent))}%`
    bar.appendChild(fill)
    return bar
}

function addSection(card, title, items, warn) {
    if (!items || !items.length) return

    card.appendChild(el("h4", warn ? "card-title warn" : "card-title", `${title} (${items.length})`))

    const ul = el("ul", "card-list")

    for (const item of items) {
        const li = el("li")
        li.appendChild(el("span", "", item.text))
        if (item.due) li.appendChild(el("small", "muted", item.due))
        ul.appendChild(li)
    }

    card.appendChild(ul)
}

function showView(name) {
    currentView = name
    for (const v of VIEWS) {
        $(`view-${v}`).hidden = v !== name
        $(`nav-${v}`).setAttribute("aria-current", v === name ? "page" : "false")
    }
    focusMain()
    document.dispatchEvent(new CustomEvent("nebula:viewchanged", { detail: name }))
}
for (const v of VIEWS) $(`nav-${v}`).addEventListener("click", () => showView(v))

window.nebula = {
    openPalette: () => { if (palette) palette.open() },
    showView: (name) => { if (VIEWS.includes(name)) showView(name) },
    focusMain: () => { focusMain() },
}

function renderBriefing(d) {
    const card = el("div", "card")

    if (d.goal) card.appendChild(el("p", "card-line", `Goal: ${d.goal}`))

    addSection(card, "Overdue", d.overdue, true)
    addSection(card, "Today", d.today, false)

    if (d.focus && d.focus.goal) {
        const hasProgress = typeof d.focus.progress === "number"
        card.appendChild(el("p", "card-line",
            hasProgress
                ? `Focus goal: ${d.focus.goal} · ${d.focus.today_focus} (${d.focus.progress}%)`
                : `Focus goal: ${d.focus.goal}`))
        if (hasProgress) card.appendChild(progressBar(d.focus.progress))
    }

    if (d.suggested) card.appendChild(el("p", "card-line", `Suggested: ${d.suggested}`))

    return card
}

function fileRows(items, parent) {
    const list = items || []
    list.forEach((item, i) => {
        const row = el("div", "file-row")
        const icon = item.type === "folder" ? "📁" : "📄"
        row.appendChild(el("span", "file-name", `${icon} ${item.name}`))
        const path = el("p", "file-path", item.meta ? `${item.rel} · ${item.meta}` : item.rel)
        path.title = item.path
        row.appendChild(path)
        if (item.actions && item.actions.length) row.appendChild(renderActions(item.actions))
        decorateRow(row, item, i, list.length)
        parent.appendChild(row)
    })
}

function renderFileList(d) {
    const card = el("div", "card")
    fileRows(d.items, card)
    keyboardList(card)
    return card
}

function renderProjectList(d) {
    const card = el("div", "card")

    for (const p of d.items || []) {
        const row = el("div", "file-row")
        row.appendChild(el("span", "file-name", `📂 ${p.name}`))

        const meta = el("p", "file-path", `${p.marker || "project"} · ${p.age}`)
        meta.title = p.path
        row.appendChild(meta)

        if (p.actions && p.actions.length) row.appendChild(renderActions(p.actions))
        card.appendChild(row)
    }

    return card
}

function renderResume(d){
    const card = el("div", "card")

    card.appendChild(el("p", "card-line strong", `📂 ${d.name}`))
    card.appendChild(el("p", "muted", `Last activity ${d.age}`))

    if (d.note) card.appendChild(el("p", "card-line", `Note to self: ${d.note}`))

    if (d.last_focus) {
        card.appendChild(el("p", "card-line",
            `Last focus: ${d.last_focus.duration} · ${d.last_focus.ended}`))
    }

    if (d.files && d.files.length) {
        card.appendChild(el("h4", "card-title", "Recently touched"))
        fileRows(d.files, card)
    }

    return card
}

function renderRecap(d) {
    const card = el("div", "card")
    card.appendChild(el("p", "card-line strong", `${d.label}: ${d.total_text} active`))

    const section = (title, rows) => {
        if (!rows || !rows.length) return
        card.appendChild(el("h4", "card-title", title))

        for (const r of rows) {
            const row = el("div", "recap-row")
            const line = el("div", "act-row")
            line.appendChild(el("span", "", r.name))
            line.appendChild(el("small", "", r.text))
            row.appendChild(line)
            row.appendChild(progressBar(r.pct))
            card.appendChild(row)
        }
    }

    section("Projects", d.projects)
    section("Apps", d.apps)

    if (d.focus && d.focus.sessions) {
        card.appendChild(el("p", "card-line", `Focus: ${d.focus.sessions} session(s), ${d.focus.text}`))
    }

    for (const note of d.notes || []) card.appendChild(el("p", "muted", `• ${note}`))

    return card
}

function renderLaunchBlock(apps, websites, projects, paths) {
    launchChips.replaceChildren()

    for (const p of paths) launchChips.appendChild(chip(`📌 ${p.name}`, `open pin ${p.name}`))
    for (const a of apps) launchChips.appendChild(chip(a.name, `open ${a.name}`))
    for (const w of websites) launchChips.appendChild(chip(`🌐 ${w.name}`, `open website ${w.name}`))
    for (const p of projects) launchChips.appendChild(chip(`📂 ${p.name}`, `resume project #${p.id}`))

    launchBlock.hidden = launchChips.children.length === 0
}

function renderReminderList(d) {
    const card = el("div", "card")
    const ul = el("ul", "card-list")

    for (const item of d.items || []) {
        const li = el("li")
        li.className = item.overdue ? "overdue" : ""

        const text = el("span", "", item.text)
        li.appendChild(text)
        li.appendChild(el("small", "muted", item.due || "no date"))
        ul.appendChild(li)

        if (item.actions && item.actions.length) {
            const wrap = el("li")
            wrap.appendChild(renderActions(item.actions))
            ul.appendChild(wrap)
        }
    }

    card.appendChild(ul)
    return card
}

function renderFocus(d) {
    const card = el("div", "card")
    card.appendChild(el("p", "card-line strong", `Focusing on: ${d.task}`))
    if (d.started_at) card.appendChild(el("p", "muted", `since ${String(d.started_at).slice(11, 16)}`))
    return card
}

function renderFocusSummary(d) {
    const card = el("div", "card")
    card.appendChild(el("p", "card-line strong", d.task))
    card.appendChild(el("p", "card-line", `Duration: ${d.duration}`))

    if (d.notes && d.notes.length) {
        const ul = el("ul", "card-list")
        for (const note of d.notes) ul.appendChild(el("li", "", `• ${note}`))
        card.appendChild(ul)
    }

    return card
}

function renderConfirm(d) {
    const card = el("div", "card")
    card.appendChild(el("p", "card-line strong", d.title || "Please confirm"))
    if (d.subtitle) card.appendChild(el("p", "muted", d.subtitle))
    return card
}

const RENDERERS = {
    briefing: renderBriefing,
    file_list: renderFileList,
    project_list: renderProjectList,
    resume: renderResume,
    reminder_list: renderReminderList,
    focus: renderFocus,
    focus_summary: renderFocusSummary,
    confirm: renderConfirm,
    recap: renderRecap,
}

function buildReply(reply) {
    const m = el("article", "msg assistant")
    const renderer = RENDERERS[reply.kind]

    m.appendChild(el("p", "bubble", reply.say || reply.response))

    if (renderer) {
        m.appendChild(renderer(reply.data || {}))
    } else if (reply.detail && !reply.needs_confirmation) {
        m.appendChild(el("p", "detail", reply.detail))
    }

    if (reply.actions && reply.actions.length) {
        m.appendChild(renderActions(reply.actions))
    }
    return m
}

function renderReply(reply) {
    messagesEl.appendChild(buildReply(reply))
    scrollDown()
}

/* -------------------------SENDING and APPROVALS---------------------------- */
function setBusy(value) {
    busy = value
    sendButton.disabled = value
    orb.dataset.busy = value ? "1" : "0"
    if (value) statusEl.textContent = "Contemplating…"
}

async function send(text, { echo = true} = {}) {
    const message = text.trim()
    if (!message || busy) return 

    setBusy(true)
    if (echo) addUser(message)
    const typing = addTyping()

    try {
        const reply = await api("/chat", { method: "POST", body: JSON.stringify({ message }) })
        typing.remove()
        renderReply(reply)
        setStatus("Connected")
    } catch (err) {
        typing.remove()
        addAssistantText(`Error: ${err.message}`)
        setStatus("Connection error", "offline")
    } finally {
        setBusy(false)
        refreshToday()
        input.focus()
    }
}

async function askInto(container, command) {
    archive(container, (c) => askInto(container, c))
    container.setAttribute("aria-busy", "true")
    container.replaceChildren(el("p", "muted", "Working…"))
    try {
        const reply = await api("/chat", { method: "POST", body: JSON.stringify({ message: command }) })
        const node = buildReply(reply)
        container.replaceChildren(node)
        remember(container, command, node)
        setStatus("Connected")
        return reply
    } catch (err) {
        container.replaceChildren(el("p", "muted", `Error: ${err.message}`))
        return null
    } finally {
        container.removeAttribute("aria-busy")
        refreshToday()
        refreshPending()
    }
}

async function answerApproval(command) {
    addUser(command)
    try {
        const reply = await api("/chat", { method: "POST", body: JSON.stringify({ message: command }) })
        renderReply(reply)
        toast(String(reply.say || reply.response || "").split("\n")[0].slice(0, 140))
    } catch (err) {
        toast(`Could not do that: ${err.message}`)
    } finally {
        refreshToday()
        refreshPending()
    }
}

/* -------------------------TODAY DRAWER--------------------------- */
function renderFocusBlock(focus, goal) {
    const active = Boolean(focus && focus.active)

    focusLine.textContent = active
        ? `Focusing on: ${focus.task || "untitled task"}`
        : "Not focusing."
    focusStart.hidden = active
    focusStop.hidden = !active
    noteForm.hidden = !active

    if (goal && goal.goal) {
        const hasProgress = typeof goal.progress === "number"
        goalLine.hidden = false
        goalLine.textContent = hasProgress
            ? `Goal: ${goal.goal} · today ${goal.today_focus} (${goal.progress}%)`
            : `Goal: ${goal.goal}`
        goalProgress.hidden = !hasProgress
        if (hasProgress) goalFill.style.width = `${Math.max(0, Math.min(100, goal.progress))}%`
    } else {
        goalLine.hidden = true
        goalProgress.hidden = true
    }
}

function renderReminderBlock(reminders) {
    reminderListEl.replaceChildren()

    if (!reminders.length) {
        reminderListEl.appendChild(el("li", "muted", "Nothing waiting on you."))
        return
    }

    for (const r of reminders) {
        const li = el("li", r.overdue ? "rem-item overdue" : "rem-item")
        const main = el("div", "rem-main")
        main.appendChild(el("span", "rem-text", r.text))
        main.appendChild(el("small", "muted", r.due ? `Due ${r.due}` : "No due date"))

        const done = el("button", "btn primary", "Done")
        done.type = "button"
        done.addEventListener("click", async () => {
            done.disabled = true
            try {
                await api(`/reminders/${r.position}/complete`, { method: "POST" })
            } catch (err) {
                addAssistantText(`I could not complete that reminder: ${err.message}`)
            }
            refreshToday()
        })

        li.append(main, done)
        reminderListEl.appendChild(li)
    }
}

function chip(label, command) {
    const b = el("button", "chip", label)
    b.type = "button"
    b.addEventListener("click", () => send(command))
    return b
}

function renderActivity(a) {
    activityList.replaceChildren()

    if (!a || !a.total_seconds) {
        activityBlock.hidden = true
        return
    }

    activityBlock.hidden = false

    const add = (label, text, strong) => {
        const li = el("li", "act-row")
        li.appendChild(el("span", "", label))
        li.appendChild(el(strong ? "span" : "small", "", text))
        activityList.appendChild(li)
    }

    add("Active", a.total_text, true)
    for (const p of a.projects || []) add(`📂 ${p.name}`, p.text)
    for (const x of (a.apps || []).slice(0, 2)) add(x.name, x.text)
}

function renderToday(t) {
    const reminders = t.reminders || []
    const overdue = reminders.filter((r) => r.overdue).length
    const active = Boolean(t.focus && t.focus.active)

    const parts = [`${reminders.length} reminder${reminders.length === 1 ? "" : "s"}`]
    if (overdue) parts.push(`${overdue} overdue`)
    parts.push(active ? "focusing" : "idle")
    todaySummary.textContent = parts.join(" . ")

    orb.dataset.state = active ? "focus" : overdue ? "alert" : "idle"

    renderFocusBlock(t.focus, t.goal)
    renderReminderBlock(reminders)
    renderLaunchBlock(t.apps || [], t.websites || [], t.projects || [], t.paths || [])
}

async function refreshToday() {
    try {
        renderToday(await api("/today"))
        if (!busy) setStatus("Connected")
    } catch (_) {
        setStatus("Connection error", "offline")
    }
}


/* --------------------------------HISTORY + PUSH EVENTS--------------------------------- */
async function loadHistory() {
    try {
        const data = await api("/conversation?limit=10")
        const turns = data.turns || []

        if (!turns.length) {
            addAssistantText("Hi! What can i help you with?")
            return
        }

        for (const turn of turns) {
            addUser(turn.user)
            if (turn.assistant) addAssistantText(turn.assistant)
        }

        const last = turns[turns.length - 1]

        if (last.assistant && last.assistant.toLowerCase().includes("reply yes")) {
            messagesEl.lastElementChild.appendChild(renderActions(CONFIRM_ACTIONS))
        }
    } catch (_) {
        addAssistantText("I could not load our recent conversation.")
    }
}

function connectEvents() {
    const source = new EventSource("/events")

    source.addEventListener("notify", (event) => {
        const data = JSON.parse(event.data)
        addNotice({ id: Number(event.lastEventId), kind: "notify", data, ts: Date.now() / 1000 }, { live: true })
        const m = addAssistantText(data.text)
        m.classList.add("notice")
        if (data.actions && data.actions.length) m.appendChild(renderActions(data.actions))
        if (data.source === "mail") document.dispatchEvent(new Event("nebula:mail"))
        refreshToday()
        refreshPending()
    })

    source.addEventListener("run_command", (event) => {
        const data = JSON.parse(event.data)
        if (data.command) send(data.command)
    })

    source.addEventListener("mail_changed", () => document.dispatchEvent(new Event("nebula:mail")))

    source.addEventListener("reminders_changed", () => { refreshToday(); refreshPending() })
    source.addEventListener("today_changed", refreshToday)
}


/* -----------------------------WIRING----------------------------- */
form.addEventListener("submit", (event) => {
    event.preventDefault()

    const text = input.value.trim()
    if (!text || busy) return

    sent.push(text)
    sentIndex = sent.length
    input.value = ""
    resizeComposer()
    send(text)
})

function recall(step) {
    const next = sentIndex + step
    if (!sent.length || next < 0 || next > sent.length) return false

    sentIndex = next
    input.value = sent[sentIndex] || ""
    resizeComposer()
    return true
}

input.addEventListener("keydown", (event) => {
    if (event.ctrlKey && event.key === "ArrowUp") {
        const lists = messagesEl.querySelectorAll(".card[data-keys]")
        if (lists.length) { event.preventDefault(); lists[lists.length - 1].focus() }
        return
    }
    if (event.key === "Enter" && !event.shiftKey) {
        event.preventDefault()
        form.requestSubmit()
    } else if (event.key === "ArrowUp" && (input.value === "" || input.value === sent[sentIndex])) {
        if (recall(-1)) event.preventDefault()
    } else if (event.key === "ArrowDown" && input.value === sent[sentIndex]) {
        if (recall(1)) event.preventDefault()
    }
})

input.addEventListener("input", resizeComposer)

todayToggle.addEventListener("click", () => {
    const opening = todayPanel.hidden
    todayPanel.hidden = !opening
    todayToggle.setAttribute("aria-expanded", String(opening))
})

focusStart.addEventListener("click", () => send("start focus"))
focusStop.addEventListener("click", () => send("stop focus"))

noteForm.addEventListener("submit", (event) => {
    event.preventDefault()
    const note = noteInput.value.trim()
    if (!note) return
    noteInput.value = ""
    send(`focus note ${note}`)
})

reminderForm.addEventListener("submit", async (event) => {
    event.preventDefault()

    const text = reminderText.value.trim()
    if(!text) return

    try {
        await api("/reminders", {
            method: "POST",
            body: JSON.stringify({ text, due: reminderDue.value || null }),
        })
        reminderText.value = ""
        reminderDue.value = ""
        refreshToday()
    } catch (err) {
        addAssistantText(`I could not add that reminder: ${err.message}`)
    }
})

$("nav-chat").addEventListener("click", () => showView("chat"))
$("nav-commands").addEventListener("click", () => showView("commands"))

document.addEventListener("nebula:view", (e) => showView(e.detail))
document.addEventListener("nebula:run", (e) => { showView("chat"); send(e.detail.command) })
document.addEventListener("nebula:prefill", (e) => { input.value = e.detail.text; resizeComposer() })
document.addEventListener("nebula:refresh", () => refreshToday())

document.querySelectorAll("[data-cmd]").forEach((button) => {
    button.addEventListener("click", () => send(button.dataset.cmd))
})

document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || !window.pywebview) return
    if (event.defaultPrevented || document.querySelector("dialog[open]")) return
    window.pywebview.api.hide()
})

window.addEventListener("focus", () => { refreshToday(); refreshPending() })
document.addEventListener("visibilitychange", () => { if (!document.hidden) { refreshToday(); refreshPending() } })
setInterval(() => { if (!document.hidden) refreshPending() }, 150000)

async function init() {
    await loadPrefs()
    initPrefsDialog()
    palette = initPalette()
    initPanels({ askInto })
    initApprovals({ answer: answerApproval })
    initCommands()
    resizeComposer()
    await refreshToday()
    await loadHistory()
    await refreshPending()
    initNotices()
    initMail()
    connectEvents()
}

init()