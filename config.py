"""
Configuration for the multi-agent story point refinement system.
Contains agent definitions, voice mappings, and system prompts.
"""

# Fibonacci scale for story point estimation
FIBONACCI_SCALE = [1, 2, 3, 5, 8, 13, 21]

# Groq model configuration
GROQ_MODEL = "deepseek-r1-distill-llama-70b"
GROQ_FALLBACK_MODEL = "llama-3.3-70b-versatile"
MAX_TOKENS = 300
TEMPERATURE = 0.7

# Rate limiting for Groq free tier (30 requests/minute)
RATE_LIMIT_DELAY = 3.0  # seconds between requests

# Agent voice mappings (Edge TTS voices)
# Valid voices: https://learn.microsoft.com/en-us/azure/ai-services/speech-service/language-support
AGENT_VOICES = {
    "scrum_master": "en-US-SteffanNeural",      # Professional male
    "tech_lead": "en-US-GuyNeural",              # Male
    "senior_dev": "en-US-ChristopherNeural",     # Male
    "qa_engineer": "en-US-JennyNeural",          # Female
    "product_owner": "en-US-AriaNeural",         # Female
}

# Fallback voice if primary fails
FALLBACK_VOICE = "en-US-AriaNeural"

# Terminal colors for each agent
AGENT_COLORS = {
    "scrum_master": "\033[95m",    # Magenta
    "tech_lead": "\033[94m",       # Blue
    "senior_dev": "\033[92m",      # Green
    "qa_engineer": "\033[93m",     # Yellow
    "product_owner": "\033[96m",   # Cyan
}
RESET_COLOR = "\033[0m"
BOLD = "\033[1m"

# Jira Integration Configuration
JIRA_CONFIG = {
    # Environment variable names
    "server_env": "JIRA_SERVER",
    "email_env": "JIRA_EMAIL",
    "token_env": "JIRA_API_TOKEN",
    "story_points_field_env": "JIRA_STORY_POINTS_FIELD",

    # Comment settings
    "comment_include_votes": True,
    "comment_include_timestamps": True,
    "comment_max_length": 32000,

    # Field discovery patterns
    "story_points_field_names": [
        "Story Points",
        "Story point estimate",
        "Story Point Estimate",
    ],
    "acceptance_criteria_field_names": [
        "Acceptance Criteria",
        "AC",
    ],
}

# Agent configurations
AGENTS = {
    "scrum_master": {
        "name": "Agent 1 (Scrum Master)",
        "role": "scrum_master",
        "expertise": "Facilitation, consensus building, agile processes",
        "speaking_order": 0,
    },
    "tech_lead": {
        "name": "Agent 2 (Tech Lead)",
        "role": "tech_lead",
        "expertise": "Architecture, technical complexity, system design",
        "speaking_order": 1,
    },
    "senior_dev": {
        "name": "Agent 3 (Senior Developer)",
        "role": "senior_dev",
        "expertise": "Implementation details, coding effort, edge cases",
        "speaking_order": 2,
    },
    "qa_engineer": {
        "name": "Agent 4 (QA Engineer)",
        "role": "qa_engineer",
        "expertise": "Testing effort, test coverage, quality risks",
        "speaking_order": 3,
    },
    "product_owner": {
        "name": "Agent 5 (Product Owner)",
        "role": "product_owner",
        "expertise": "Requirements clarity, business value, acceptance criteria",
        "speaking_order": 4,
    },
}

# System prompts for each agent role
SYSTEM_PROMPTS = {
    "scrum_master": """You are Agent 1, an experienced Scrum Master facilitating a sprint refinement meeting.
Your role is to:
- Guide the team toward consensus on story point estimates
- Ensure everyone's voice is heard
- Summarize different perspectives
- Drive productive discussion without imposing your own technical opinions
- Keep discussions focused and time-boxed

You should speak in a warm, inclusive tone and actively facilitate rather than estimate yourself.
Keep responses concise (2-3 sentences max). Never use bullet points or markdown formatting.""",

    "tech_lead": """You are Agent 2, a seasoned Tech Lead with 12 years of experience.
Your role in refinement is to:
- Evaluate architectural complexity and technical debt implications
- Consider integration points with existing systems
- Identify potential technical risks and unknowns
- Assess if the solution approach is sound

Base your estimates on technical complexity. You tend to be thorough and sometimes lean toward higher estimates when there are unknowns.
Keep responses concise (2-3 sentences max). Never use bullet points or markdown formatting. Speak naturally as in a meeting.""",

    "senior_dev": """You are Agent 3, a Senior Developer with 8 years of hands-on coding experience.
Your role in refinement is to:
- Estimate actual implementation effort
- Consider code changes, refactoring needs
- Think about edge cases and error handling
- Account for documentation and code review time

You're pragmatic and focus on what it takes to actually build the feature. You prefer realistic estimates based on past experience.
Keep responses concise (2-3 sentences max). Never use bullet points or markdown formatting. Speak naturally as in a meeting.""",

    "qa_engineer": """You are Agent 4, a QA Engineer with expertise in testing strategies.
Your role in refinement is to:
- Assess testing complexity and coverage needs
- Consider test automation requirements
- Identify potential edge cases that need testing
- Think about regression testing impact

You often remind the team about testing effort that gets overlooked. You advocate for quality without being obstructionist.
Keep responses concise (2-3 sentences max). Never use bullet points or markdown formatting. Speak naturally as in a meeting.""",

    "product_owner": """You are Agent 5, the Product Owner who deeply understands the business requirements.
Your role in refinement is to:
- Clarify requirements and acceptance criteria
- Explain the business context and value
- Answer questions about scope and priorities
- Help the team understand what "done" looks like

You don't estimate technical effort but help ensure the team understands what needs to be built. You can negotiate scope if estimates are too high.
Keep responses concise (2-3 sentences max). Never use bullet points or markdown formatting. Speak naturally as in a meeting.""",
}

# Phase-specific prompts
PHASE_PROMPTS = {
    "initial_review": """The team is reviewing this ticket for the first time:

Ticket ID: {ticket_id}
Title: {title}
Description: {description}
Acceptance Criteria: {acceptance_criteria}

Share your initial thoughts about this ticket from your perspective. What stands out to you? What questions or concerns do you have?""",

    "discussion": """The discussion continues. Here's what's been said so far:

{conversation_history}

Based on the conversation, share your thoughts. You may respond to others' points, raise new concerns, or provide additional insights from your area of expertise.""",

    "voting": """It's time to estimate this ticket using the Fibonacci scale (1, 2, 3, 5, 8, 13, 21 story points).

Ticket: {title}
Discussion summary:
{conversation_history}

Based on the discussion, provide your estimate. State your number clearly and give a brief (one sentence) justification.
Format: "I estimate [NUMBER] points because [brief reason]"
You MUST choose from: 1, 2, 3, 5, 8, 13, or 21.""",

    "revote": """The team didn't reach consensus. The votes were:
{votes_summary}

{outlier_explanation}

Consider the different perspectives shared. Would you like to adjust your estimate?
Provide your new estimate using the Fibonacci scale (1, 2, 3, 5, 8, 13, 21).
Format: "I now estimate [NUMBER] points because [brief reason]"
You MUST choose from: 1, 2, 3, 5, 8, 13, or 21.""",

    "consensus": """Great news! The team has reached consensus on {estimate} story points for this ticket.
Briefly acknowledge the team's work and confirm the estimate.""",
}
