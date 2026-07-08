# AI Agent Skills: A Complete Guide

Great question! Agent Skills have become one of the hottest topics in AI development recently. Let me break this down in a clear, structured way.

---

## 🧩 1. What Are Agent Skills?

An **Agent Skill** is a **modular, self-contained package of domain knowledge and procedural logic** ("know-how") that teaches an AI agent exactly how to perform a specific, repeatable workflow.

- Originally introduced by **Anthropic (Claude)** and quickly adopted as an **open standard** across OpenAI, Google, and other platforms.
- Technically, a Skill is just a **directory (folder)** containing a special file called `SKILL.md`.
- This file holds **metadata, rules, and step-by-step instructions**.
- Skills can optionally bundle **custom scripts, reference documents, and templates**.

Think of a Skill as giving your AI agent a **specialized "playbook"** for one specific job.

---

## 🎯 2. Why Do We Need Skills?

Skills solve several major architectural pain points:

| Problem | How Skills Solve It |
|---------|---------------------|
| **Context Bloat** | No more cramming everything into massive system prompts that waste tokens and fragment LLM attention. |
| **Lack of Procedural Knowledge** | LLMs struggle with complex multi-step workflows. Skills give them "procedural memory." |
| **Lack of Portability** | Built on a filesystem-based open standard, so write once and reuse across frameworks/models. |
| **Cost & Performance** | Only loads what's needed, when it's needed. |

---

## 🔄 3. Before Skills: What Existed?

Before Skills became standard, developers relied on:

### **System Prompts**
Massive blocks of text containing all rules, edge-cases, and instructions. Problems: token-heavy, attention fragmentation, ignored instructions.

### **Tools / Functions** (e.g., MCP - Model Context Protocol)
Functions that let agents take actions like API calls or database queries.

### ⚠️ Important: Skills Don't Replace Tools — They Orchestrate Them

| Aspect | Tools | Skills |
|--------|-------|--------|
| Role | The "hands" — execute actions | The "brain's expertise" — decision logic |
| Example | "Call the Stripe API" | "If Stripe returns refund error → format ticket using template X → alert billing team" |

So Skills add the **business logic layer** that was previously stuffed into bloated system prompts.

---

## ⚙️ 4. How Do Skills Work? (Progressive Disclosure)

Skills use an efficient 3-stage mechanism called **Progressive Disclosure**:

### **Stage 1 — Discovery**
At startup, the agent scans your `/skills` folder and loads only the **metadata** (name + description). Very few tokens consumed.

### **Stage 2 — Activation**
When a user prompts the agent, it checks if the request **semantically matches** any skill description. If yes, it dynamically loads the full `SKILL.md` instructions.

### **Stage 3 — Execution**
The agent follows the markdown instructions step-by-step. If the skill includes Python/bash scripts, it runs them — and only the **final output** consumes the token limit (not the raw code).

---

## 📊 5. Real-Time Scenario: Monthly Customer Churn Analysis

**The Goal:** Generate a monthly customer churn report.

### ❌ Without a Skill:
The agent might guess metrics, hallucinate formulas, or format the report inconsistently.

### ✅ With a Skill:
You simply prompt: *"Run the May churn analysis."*

The agent activates the `churn-analysis` skill, which instructs it to:

1. **Pull data** → Use database tool to fetch retention metrics with specific granularity.
2. **Clean data** → Run a bundled Python script from `/scripts` folder to scrub anomalies.
3. **Format output** → Use the branded Markdown template from the `/assets` folder.
4. **Deliver** → Return the final report without wasting tokens on intermediate processing.

Result: **Consistent, accurate, repeatable reports every month.**

---

## 🛠️ 6. How to Create Your Own Custom Skill

You only need a **text editor** and an agent framework that supports the open standard (Claude Code, Spring AI, AnythingLLM, etc.).

### Step-by-Step Creation:

#### **Step 1: Create a Folder**
Name it after your task, e.g., `invoice-processor/`

#### **Step 2: Create `SKILL.md`**
Inside the folder, create a file called `SKILL.md`.

#### **Step 3: Add YAML Metadata at the Top**
This is what the AI uses to know **when to trigger** the skill:

```yaml
---
name: invoice-processor
description: Use this skill to extract data from vendor PDF invoices and format it into standard JSON.
---
```

#### **Step 4: Write the Instructions (Markdown)**
Below the YAML, write detailed steps, constraints, and tone:

```markdown
# Invoice Processor

## Steps
1. Read PDF from given path
2. Extract: vendor name, invoice number, date, line items, total
3. Validate totals match line item sums
4. Output as standardized JSON using template in /templates

## Rules
- Reject invoices missing vendor tax ID
- Flag amounts above $10,000 for manual review
```

#### **Step 5: Bundle Optional Assets**
Inside `invoice-processor/`, add subfolders:
- `/scripts` → custom Python or bash code
- `/templates` → output styles or formats
- `/references` → supporting docs

---

## ▶️ 7. How to Run Your Skill

1. **Install:** Move your `invoice-processor/` folder into the agent's designated `/skills` directory.
2. **Invoke Naturally:** Open the agent interface and prompt naturally:
   > *"Please process the invoices in my downloads folder."*
3. **Watch Execution:** The agent will:
   - Scan available skills
   - Match your request to the `invoice-processor` description
   - Load the full instructions
   - Execute scripts/tools as needed
   - Return the final processed JSON

---

## 📌 Quick Summary

| Concept | Key Takeaway |
|---------|-------------|
| **What** | Folder + `SKILL.md` containing procedural know-how |
| **Why** | Solves context bloat, adds procedural memory, ensures portability |
| **Replaces** | Bloated system prompts (works alongside Tools) |
| **How** | Progressive disclosure → Discovery → Activation → Execution |
| **Build** | Folder → `SKILL.md` with YAML + Markdown → optional scripts |
| **Run** | Drop into `/skills` folder → prompt naturally |

---

💡 **Recommendation:** Since this is a fast-evolving area, verify the latest implementation details directly from the official documentation of your chosen platform (Claude, Spring AI, AnythingLLM, etc.), as syntax and conventions may evolve.