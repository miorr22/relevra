"""Presentation-only feedback; no changes to classifier or evidence extraction."""

def skill_suggestion(item):
    skill = item.get("skill", "").replace("_", " ")
    states = set(item.get("evidence_states", []))
    details = {
        "python": "Describe the script or application, what it automated, and the result. Include a project link if available.",
        "sql": "Explain the database task and queries you wrote, such as joins or reporting. Include data scale or measured improvements only if documented.",
        "git": "Explain how you used commits, branches or code reviews in the project. Mention a repository link if it is available to share.",
        "software testing": "Describe the testing approach, functions tested and defects identified. Include test coverage or test counts only if you recorded them.",
        "software development": "Describe the application you developed, your own contribution and the users or problem it served.",
        "javascript": "Describe the interface or feature you built and how it improved the user workflow. Link a working example if available.",
        "html": "Describe the web pages you created and the structure or accessibility work you actually completed.",
        "css": "Describe the responsive layouts or styling you implemented. Include a portfolio example if available.",
        "excel": "Describe the spreadsheet task and formulas, pivot tables or reports you actually used, together with the outcome.",
        "project management": "Explain the project scope, your responsibilities, planning approach and delivery outcome.",
        "communication": "Give a specific example of communicating with a team, customer or stakeholder and the resulting outcome.",
        "leadership": "Describe whom you guided, the responsibility you held and the outcome of your contribution.",
        "customer service": "Describe the customer issue you handled, the action you took and the outcome you can support.",
        "data analysis": "Identify the data, analysis tools, question investigated and decision or finding supported by your work.",
        "recruitment": "Describe the hiring activities you performed, your role and any documented hiring outcomes.",
        "accounting": "Describe the accounts, reconciliations or financial records you handled and how accuracy was checked.",
        "marketing": "Describe the campaign, target audience, channels and results supported by your records.",
    }
    specific = details.get(skill.lower(), "Describe a specific task involving " + skill + ", your contribution and the outcome. Include supporting work only if available.")
    if "affirmative" in states and states & {"negative", "aspirational", "limited"}:
        return "Clarify the conflicting statements and your current level before adding stronger claims. " + specific
    if "negative" in states:
        return "Review the negative context. Do not present this as experience you have. If this is a genuine gap, consider a relevant learning task and add evidence only after completing it."
    if "affirmative" in states:
        return "Strengthen the action example already detected. " + specific
    if "aspirational" in states:
        return "Keep learning or interest separate from demonstrated experience. If you complete a relevant exercise or project, describe it accurately. " + specific
    if "limited" in states:
        return "State your current level and the scope of what you have actually done. " + specific
    if "mention_only" in states:
        return "A skill mention alone gives limited context. If you have practical experience, add a supporting example. " + specific
    return "No matching mention was detected. Add this skill only if it reflects your actual experience. Otherwise, consider a learning project relevant to the job. " + specific

def evidence_display_row(item):
    states = set(item.get("evidence_states", []))
    if "affirmative" in states and states & {"negative", "aspirational", "limited"}:
        label, tone, advice = "Conflicting context", "review", "Clarify when and how you used this skill, including your current level."
        order = ["affirmative", "negative", "aspirational", "limited", "mention_only"]
    elif "negative" in states:
        label, tone, advice = "Negative context", "review", "Review the quoted context and state your actual experience accurately."
        order = ["negative", "aspirational", "limited", "mention_only"]
    elif "affirmative" in states:
        label, tone, advice = "Action context found", "positive", "Keep this example. Add a specific outcome if you can support it."
        order = ["affirmative", "mention_only"]
    elif "aspirational" in states:
        label, tone, advice = "Learning or interest", "review", "Distinguish learning from practical experience. Add a completed example when available."
        order = ["aspirational", "limited", "mention_only"]
    elif "limited" in states:
        label, tone, advice = "Basic or limited level", "review", "Describe the scope of your experience and give a truthful example."
        order = ["limited", "mention_only"]
    elif "mention_only" in states:
        label, tone, advice = "Mention only", "neutral", "Add a project or work example showing how you applied this skill, if available."
        order = ["mention_only"]
    else:
        label, tone, advice = "No mention detected", "neutral", "If you have relevant experience, add a truthful example; otherwise consider learning opportunities."
        order = []
    spans = item.get("excerpts", [])
    # Prefer action/context excerpts over repeated skills-list mentions.
    ranked = sorted(spans, key=lambda x: order.index(x.get("status")) if x.get("status") in order else len(order))
    unique = []
    for span in ranked:
        text = span.get("text", "")
        if text and text not in unique:
            unique.append(text)
    # In conflicting cases, show both contexts before any extra same-state excerpts.
    if tone == "review" and "affirmative" in states:
        selected = []
        for wanted in order:
            found = next((x.get("text") for x in ranked if x.get("status") == wanted and x.get("text") not in selected), None)
            if found:
                selected.append(found)
        unique = selected + [x for x in unique if x not in selected]
    aliases = {"sql": "SQL", "git": "Git", "python": "Python", "software_testing": "Software Testing", "javascript": "JavaScript", "html": "HTML", "css": "CSS", "aws": "AWS"}
    skill = item.get("skill", "")
    return dict(skill=aliases.get(skill, skill.replace("_", " ").title()), label=label, tone=tone, advice=item.get("display_suggestion", skill_suggestion(item)), excerpts=unique)