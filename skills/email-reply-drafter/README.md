# 📧 Skill: Email Reply Drafter

## 🎯 Description
An AI Agent Skill (also runnable standalone) that drafts professional or casual email replies.

## 🎬 Three Ways to Run

### Mode 1: Standalone CLI (Interactive)
```bash
python email_drafter.py
```

### Mode 2: As an AI Agent Skill
Drop this folder into your agent's skills directory, then say:
> *"Draft a casual email to Sarah saying I'll send the report by Friday."*

### Mode 3: Direct Script (Agent-Style)
```bash
python scripts/draft_email.py \
  --recipient "Sarah" \
  --message "I'll send the report by Friday" \
  --tone "Casual" \
  --sender "John"
```

## 📁 Files in This Skill
| File | Purpose |
|------|---------|
| `SKILL.md` | Instructions for AI agents |
| `email_drafter.py` | Interactive standalone version |
| `scripts/draft_email.py` | Agent-callable script with CLI args |
| `templates/professional.txt` | Professional tone template |
| `templates/casual.txt` | Casual tone template |

## 🎨 Customizing Templates
Edit the `.txt` files in `templates/` to change wording. Use these placeholders:
- `{{RECIPIENT}}` — Will be replaced with recipient's name
- `{{MESSAGE}}` — Will be replaced with the user's key message
- `{{SENDER}}` — Will be replaced with the sender's name

## 📤 Sample Output (Casual Tone)
```text
Hi Sarah,

Thank you for reaching out.

I'll send the report by Friday.

Please let me know if you need any further information.

Best,
John
```