# 🛠️ AI Agent Skills Project

A collection of two production-ready **AI Agent Skills** that follow the open Skills standard. Each skill can be:

- ✅ Run **standalone** from the command line
- ✅ Invoked by an **AI Agent** (Claude, GPT, etc.) using natural language

---

## 📦 What's Inside

| Skill | Trigger Phrase Example | Purpose |
|-------|------------------------|---------|
| **Daily Standup Formatter** | *"Format my standup for today"* | Converts updates into Slack/Teams-ready format |
| **Email Reply Drafter** | *"Draft a professional reply to Sarah"* | Generates polished email replies |

---

## 📁 Project Structure

```text
skills_project/
├── README.md
├── daily_standup_formatter/
│   ├── SKILL.md
│   ├── README.md
│   ├── standup_formatter.py
│   └── scripts/
│       └── format_standup.py
└── email_reply_drafter/
    ├── SKILL.md
    ├── README.md
    ├── email_drafter.py
    ├── scripts/
    │   └── draft_email.py
    └── templates/
        ├── professional.txt
        └── casual.txt
```

---

## 🎯 Two Ways to Use These Skills

### **Mode 1: Standalone CLI (No AI Agent Required)**
Just run the Python scripts directly — perfect for quick testing.

### **Mode 2: AI Agent Mode (Requires Claude Code, AnythingLLM, or similar)**
Drop the skill folders into your agent's `/skills` directory and invoke them with natural language.

---

## ✅ Prerequisites

- **Python 3.x**
- **(Optional)** An AI agent platform that supports the Skills standard:
  - [Claude Code](https://claude.com/claude-code)
  - [AnythingLLM](https://anythingllm.com)
  - Spring AI, LangChain, etc.

---

## 🚀 Setup Instructions

### Step 1: Create the Project Structure
```bash
mkdir -p skills_project/daily_standup_formatter/scripts
mkdir -p skills_project/email_reply_drafter/scripts
mkdir -p skills_project/email_reply_drafter/templates
```

### Step 2: Add All Files
Create each file shown in the structure with the code provided.

### Step 3a (Standalone): Run from CLI
```bash
cd skills_project/daily_standup_formatter
python standup_formatter.py
```

### Step 3b (AI Agent): Install Skills
Copy or symlink the skill folders into your agent's skills directory:
```bash
cp -r daily_standup_formatter ~/.claude/skills/
cp -r email_reply_drafter ~/.claude/skills/
```
*(Path varies by agent — check your agent's documentation)*

Then prompt naturally:
> *"Hey, can you format my daily standup? I finished the API yesterday, working on UI today, no blockers."*

---

## 🧪 Testing the AI Agent Mode

Once installed, test by saying any of these:
- *"Format my standup"*
- *"Draft a professional email reply to John about the meeting"*
- *"Create a casual email saying I'll be late"*

The agent will detect intent → load the matching SKILL.md → execute the script → return formatted output.

---

## 📝 License
Free to use, modify, and distribute.

**Happy Automating! 🎉**