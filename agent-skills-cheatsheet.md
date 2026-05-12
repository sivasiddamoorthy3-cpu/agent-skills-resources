# 🚀 Agent Skills - Quick Cheat Sheet

## 🔑 What is a Skill?
A **folder** containing a `SKILL.md` file that teaches an AI agent how to perform a specific task.

```
my-skill/
├── SKILL.md          ← Required (instructions + metadata)
├── scripts/          ← Optional (Python, Bash, etc.)
├── templates/        ← Optional (output formats)
└── references/       ← Optional (supporting docs)
```

---

## ⚡ The 3-Stage Lifecycle

| Stage | What Happens | Token Cost |
|-------|--------------|------------|
| 1. **Discovery** | Agent scans `/skills` folder, reads only metadata | Very Low |
| 2. **Activation** | User prompt matches description → loads full SKILL.md | Medium |
| 3. **Execution** | Agent runs steps, executes scripts | Output Only |

---

## ✅ Skill vs ❌ Tool vs 📜 System Prompt

| Feature | System Prompt | Tool | Skill |
|---------|--------------|------|-------|
| **Purpose** | Global rules | Take action | Procedural know-how |
| **Loading** | Always loaded | Always available | On-demand |
| **Token Use** | High (always) | Low | Low until triggered |
| **Reusable** | No | Yes | Yes (portable) |

---

## 🛠️ Minimum Requirements to Build a Skill

- ✅ A folder
- ✅ A `SKILL.md` file
- ✅ YAML frontmatter (`name` + `description`)
- ✅ Markdown instructions
- ⚙️ (Optional) Scripts, templates, references

---

## 🎯 Best Practices

1. **Be specific in `description`** — this is how the agent decides when to trigger it
2. **Use clear numbered steps** — LLMs follow ordered lists better
3. **Define "Rules" and "Constraints"** — prevent unwanted behavior
4. **Bundle templates** — guarantees output consistency
5. **Keep one skill = one job** — avoid "mega-skills"
6. **Test with edge cases** — try ambiguous prompts to ensure correct triggering

---

## 🚦 Common Pitfalls to Avoid

| ❌ Don't | ✅ Do |
|---------|------|
| Vague descriptions like "Helps with stuff" | Specific: "Extracts data from vendor PDFs" |
| Overlapping skill descriptions | Make each skill distinct |
| Hardcoded file paths | Use relative paths or variables |
| Mixing multiple workflows | One skill = one purpose |

---

## 📞 Quick Commands

```bash
# Create skill structure
mkdir -p my-skill/{scripts,templates,references}
touch my-skill/SKILL.md

# Move to agent's skills folder
mv my-skill/ /path/to/agent/skills/
```