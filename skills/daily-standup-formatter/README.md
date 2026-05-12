# 📣 Skill: Daily Standup Formatter

## 🎯 Description
An AI Agent Skill (also runnable standalone) that formats daily updates into Slack/Teams-ready messages.

## 🎬 Two Ways to Run

### Mode 1: Standalone CLI (Interactive)
```bash
python standup_formatter.py
```

### Mode 2: As an AI Agent Skill
Drop this folder into your agent's skills directory, then say:
> *"Format my standup. Yesterday I did X, today I'm doing Y, no blockers."*

### Mode 3: Direct Script (Agent-Style)
```bash
python scripts/format_standup.py \
  --yesterday "Completed login API" \
  --today "Building dashboard UI" \
  --blockers "None"
```

## 📁 Files in This Skill
| File | Purpose |
|------|---------|
| `SKILL.md` | Instructions for AI agents |
| `standup_formatter.py` | Interactive standalone version |
| `scripts/format_standup.py` | Agent-callable script with CLI args |

## 📤 Sample Output
```text
Good morning team! ☀️

**Yesterday:**
- Completed login API

**Today:**
- Building dashboard UI

**Blockers:**
- None
```