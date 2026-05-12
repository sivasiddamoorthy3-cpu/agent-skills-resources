---
name: [your-skill-name-in-kebab-case]
description: Use this skill when the user wants to [SPECIFIC TRIGGER ACTION]. This skill handles [WHAT IT DOES] and produces [EXPECTED OUTPUT].
version: 1.0.0
author: [Your Name]
---

# [Skill Display Name]

## 🎯 Purpose
Briefly describe what this skill accomplishes and why it exists.
Example: "This skill automates the extraction of structured data from vendor invoices and outputs standardized JSON for accounting integration."

---

## 📋 Prerequisites
List anything required before this skill can run:
- [ ] Access to [TOOL/API NAME]
- [ ] Input file located at [PATH]
- [ ] Required credentials: [CREDENTIAL_TYPE]
- [ ] Dependencies installed: [LIBRARY_NAME]

---

## 🔄 Workflow Steps

### Step 1: [Action Name]
- Description of what to do
- Expected input: [INPUT TYPE]
- Use tool: `[TOOL_NAME]` (if applicable)

### Step 2: [Action Name]
- Description of what to do
- Run script: `scripts/[script_name].py` (if applicable)
- Validation: Ensure [CONDITION] is met

### Step 3: [Action Name]
- Use template from: `templates/[template_name].md`
- Format the output as [FORMAT]

### Step 4: Deliver
- Return final output to user
- Include summary of [WHAT WAS DONE]

---

## ✅ Rules & Constraints

**MUST DO:**
- Always validate input before processing
- Follow the template in `templates/` folder
- Report errors with clear context

**MUST NOT DO:**
- Never expose sensitive credentials
- Do not skip validation steps
- Do not modify input source files

---

## 🚨 Error Handling

| Error Type | Action |
|------------|--------|
| Missing input file | Stop and ask user for correct path |
| Invalid format | Log issue and request clarification |
| API failure | Retry up to 3 times, then alert user |

---

## 📤 Output Format

Describe exactly what the final output should look like:

```json
{
  "status": "success",
  "data": { ... },
  "summary": "..."
}
```

---

## 💡 Example Usage

**User says:** *"[Example natural-language prompt that should trigger this skill]"*

**Agent should:**
1. Recognize the intent
2. Execute steps 1–4 above
3. Return formatted output

---

## 📚 References
- See `references/[doc_name].md` for additional context
- External docs: [URL]

---

## 📝 Changelog
- **v1.0.0** — Initial release