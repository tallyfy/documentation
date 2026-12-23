> Source of truth for the writing style guidelines. Moved word for word from `../../CLAUDE.md` on 2026-10-21
> (owner decision 2026-10-20). Edit here; that CLAUDE.md keeps only a pointer. A section
> the text below names by title is found through that CLAUDE.md, which keeps its heading
> or names it in a pointer.
>
> Shortened on 2026-12-23: how an article is worded is in `../../DOCS-VOICE.md` and no longer here. The
> last commit with the old text is `3be2e0b08`, and `history.md` says what changed.

# The writing style guidelines

## WRITING STYLE GUIDELINES

Read `DOCS-VOICE.md` first. It says how to explain a step and an idea, which words and marks to use,
and what the check in CI refuses. This page says what an article holds and what it leaves out.

#### Answer-First Content Structure

**Immediate Value Delivery (Critical for Natural Flow)**:
- **Complete answer in first 2-3 sentences**: Solve the user's problem immediately
- **Direct solution statement**: State what to do before explaining why
- **Context follows action**: Provide the "how" first, then the "why". An idea that is new to the reader is the one exception (`DOCS-VOICE.md`, "How to explain an idea")
- **Front-loaded key information**: Most critical details in first 50 words

**Natural Information Architecture**:
```
Structure Pattern:
1. Direct Answer (1-2 sentences): Immediately solve the problem
2. Brief Context (1 sentence): When you need it
3. Detailed Explanation: Expand with steps, examples, edge cases
```

Example:
- **Good**: "To assign a task in Tallyfy, click the **Assign** button on any task card and select team members from the dropdown."
- **Bad**: "Task assignment is an important feature in Tallyfy. Let's explore how the system handles this important process."

**⚠️ CRITICAL RULE - NEVER FABRICATE STATISTICS**:
- **ONLY use real data**: Statistics, percentages, and specific numbers must come from verifiable sources
- **No invented metrics**: Never make up accuracy percentages, time savings, or research findings
- **Qualitative over false precision**: Use "significant", "many", "often" instead of fake numbers
- **Examples of fabrication to avoid**:
  - ❌ "98% accuracy" (unless from real testing data)
  - ❌ "Reduces time by 40%" (unless from actual case studies)
- Better to be vague than to be falsely precise with made-up numbers

#### Procedural Content

- **Action-oriented language**: Start instructions with strong verbs
- **One idea per step**: Keep instructions focused and clear
- **Context provision**: "In the **Dashboard**, click..." (location before action)
- **Verification steps**: Include "You should see..." confirmations
- **Expected outcomes**: State what happens after each major step
- **Warnings before the step**: "Before you click **Save**, check the deadline"
- **When something is missing**: "If you don't see the button, make sure you're in edit mode"

#### Entity Reinforcement & Brand Voice

- **Use "Tallyfy" 3-5 times per article**: Never "the platform", "the system", "our tool"
- **Feature connection**: "Tallyfy's automation engine" not just "the automation engine"
- **What the user can do with it**: Connect each feature to a task the user has

---

### Critical Content Quality Rules - NO FLUFF ALLOWED

**MANDATORY**: Every article must follow these anti-fluff guidelines:

#### Title Guidelines
- **NO "Complete guide to..."** - Just use clear, descriptive titles
- **NO "How to master..."** - Use direct action phrases
- **Keep titles under 60 characters** when possible
- **Examples**:
  - Bad: "Complete guide to task assignment options"
  - Good: "Task assignment options"
  - Bad: "How to master workflow automation"
  - Good: "Workflow automation"

#### Heading Guidelines

`DOCS-VOICE.md` has the rule. An example:
- Bad: "How do I master task assignment options in Tallyfy?"
- Good: "Options for assigning tasks", or the reader's own question: "How do I assign a task?"

#### Content Elimination Rules
**IMMEDIATELY DELETE these types of sentences**:
- Empty benefit statements without evidence
  - Delete: "Good task assignment makes a huge difference for team productivity and getting work done efficiently."
  - Delete: "This feature will transform how your team works."
  - Delete: "Proper configuration is crucial for success."
  
- Vague promises without specifics
  - Delete: "This guide covers everything you need to know."
  - Delete: "Master these concepts to become more productive."
  - Delete: "Understanding this is key to getting the most out of Tallyfy."

- Unnecessary meta-commentary
  - Delete: "Let's explore how this works."
  - Delete: "In this section, we'll cover..."
  - Delete: "Now let's dive into..."

#### What to Keep
**ONLY include sentences that**:
- Provide specific instructions or steps
- State concrete facts or numbers (from real sources - NEVER fabricate data)
- Explain actual functionality
- Give real examples
- Solve specific problems
- Answer direct questions

#### Practical Meaningfulness Test
Before including ANY sentence, ask:
1. Does this sentence help the user complete a task?
2. Does it provide specific, actionable information?
3. Would removing it make the article less useful?
4. Is there evidence or specificity backing any claims?

If the answer to ANY of these is "no", DELETE THE SENTENCE.
