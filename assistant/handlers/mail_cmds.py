from assistant import mail_rules
from assistant.registry import command


@command("show_mail_rules", "memory", patterns=("mail rules", "show mail rules"),
         help="See who gets through: mail rules")
def show_mail_rules(ctx):
    rules = mail_rules.load()
    if not rules:
        return "No mail rules yet. Try: mail rule add vip sender boss@work.com"
    return "Mail rules (first match wins):\n" + "\n".join(f"{i}. {mail_rules.describe(r)}" for i, r in enumerate(rules, 1))


@command("mail_rule_add", "memory", prefixes=("mail rule add ",),
         help="Choose who gets through: mail rule add vip sender boss@work.com")
def mail_rule_add(ctx):
    parts = ctx.rest("mail rule add ").split(None, 2)
    if len(parts) < 3:
        return "Use this format: mail rule add vip|mute sender|domain|subject|label <text>"
    return mail_rules.add(parts[0].lower(), parts[1].lower(), parts[2])[1]


@command("mail_rule_remove", "memory", prefixes=("mail rule remove ",),
         help="Delete a mail rule by number: mail rule remove 2")
def mail_rule_remove(ctx):
    return mail_rules.remove(ctx.rest("mail rule remove ").strip())[1]