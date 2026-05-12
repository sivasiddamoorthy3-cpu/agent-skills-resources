---
name: daily-standup-formatter
description: Use this skill when the user wants to format their daily standup updates into a clean, structured message for Slack, Microsoft Teams, or any team chat tool. Triggers on phrases like "format my standup", "create my daily update", "prepare my scrum update", or when the user provides yesterday/today/blockers information.
version: 1.0.0
author: Your Name
---

# Daily Standup Formatter

## 🎯 Purpose
Converts raw daily work updates into a professional, emoji-enhanced standup message ready to paste into team chat tools.

## 📋 Prerequisites
- Python 3.x available in the environment
- User must provide three pieces of information:
  1. What they did yesterday
  2. What they're working on today
  3. Any blockers (or "None")

## 🔄 Workflow Steps

### Step 1: Gather Information
- If the user has not provided all three pieces of info, politely ask for the missing ones
- Do NOT proceed until all 3 inputs are collected

### Step 2: Execute the Script
- Run: `scripts/format_standup.py`
- Pass arguments in this order: `--yesterday "..." --today "..." --blockers "..."`

### Step 3: Return the Output
- Display the formatted standup message exactly as returned by the script
- Wrap it in a code block for easy copying

## ✅ Rules & Constraints

**MUST DO:**
- Always include all three sections (Yesterday/Today/Blockers)
- Use the exact emoji and formatting from the template
- If blockers field is empty, write "None"

**MUST NOT DO:**
- Do not invent or assume work the user didn't mention
- Do not add personal opinions or commentary
- Do not skip the script execution step

## 📤 Output Format

```text
Good morning team! ☀️

**Yesterday:**
- [Yesterday's work]

**Today:**
- [Today's work]

**Blockers:**
- [Blockers or "None"]
```

## 💡 Example Usage

**User says:** *"Format my standup. Yesterday I finished the login API. Today I'm building the dashboard. No blockers."*

**Agent should:**
1. Recognize this is a standup formatting request
2. Run `scripts/format_standup.py --yesterday "finished the login API" --today "building the dashboard" --blockers "None"`
3. Return the formatted output

## 📝 Changelog
- **v1.0.0** — Initial release