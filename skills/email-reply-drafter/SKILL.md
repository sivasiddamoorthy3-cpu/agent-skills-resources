---
name: email-reply-drafter
description: Use this skill when the user wants to draft a professional or casual email reply. Triggers on phrases like "draft an email", "write a reply to", "compose an email", "respond to [name]", or when the user provides recipient name and key message points. Supports both Professional and Casual tones.
version: 1.0.0
author: Your Name
---

# Email Reply Drafter

## 🎯 Purpose
Generates polished email replies in either Professional or Casual tone using pre-defined templates.

## 📋 Prerequisites
- Python 3.x available
- Templates folder accessible at `templates/`
- User must provide:
  1. Recipient's name
  2. Key message/points
  3. Tone preference (Professional or Casual) — default to Professional if unclear
  4. Sender's name (or use "[Your Name]" placeholder)

## 🔄 Workflow Steps

### Step 1: Detect Intent
- Confirm the user wants to draft an email
- Identify if a tone is mentioned ("formal", "professional" → Professional; "casual", "friendly", "informal" → Casual)

### Step 2: Collect Missing Info
- If recipient or message is missing, ask the user before proceeding
- Default sender name to "[Your Name]" if not provided

### Step 3: Execute the Script
- Run: `scripts/draft_email.py`
- Pass: `--recipient "..." --message "..." --tone "..." --sender "..."`

### Step 4: Return the Drafted Email
- Display the output in a code block
- Mention which tone was used

## ✅ Rules & Constraints

**MUST DO:**
- Always use the templates from `templates/` folder
- Default to "Professional" tone if user is ambiguous
- Include greeting, body, and sign-off

**MUST NOT DO:**
- Do not add fake commitments or info not provided by the user
- Do not mix tones (don't use "Hi" with "Sincerely")
- Do not skip the script execution

## 📤 Output Format (Professional)

```text
Dear [Recipient],

Thank you for reaching out.

[Key message].

Please let me know if you need any further information.

Sincerely,
[Sender]
```

## 📤 Output Format (Casual)

```text
Hi [Recipient],

Thank you for reaching out.

[Key message].

Please let me know if you need any further information.

Best,
[Sender]
```

## 💡 Example Usage

**User says:** *"Draft a casual reply to Sarah saying I'll send the report by Friday. Sign as John."*

**Agent should:**
1. Detect intent + extract: recipient=Sarah, message=I'll send the report by Friday, tone=Casual, sender=John
2. Run `scripts/draft_email.py --recipient "Sarah" --message "I'll send the report by Friday" --tone "Casual" --sender "John"`
3. Return the drafted email

## 📝 Changelog
- **v1.0.0** — Initial release