# Multi-Agent Story Point Refinement System

A multi-agent AI system that simulates a sprint refinement meeting with 5 AI agents discussing and estimating Jira tickets — just like a real development team on a video call.

## Features

- **5 AI Agents** with distinct roles and personalities:
  - Scrum Master — facilitates discussion and drives consensus
  - Tech Lead — evaluates architectural complexity
  - Senior Developer — focuses on implementation effort
  - QA Engineer — considers testing effort and quality risks
  - Product Owner — clarifies requirements and business value

- **Teams-Style Video Call Simulation** — realistic meeting flow with participant grid, screen sharing, reactions, and chat messages

- **Two Interfaces**:
  - **CLI** — colored terminal output with voice synthesis
  - **Web UI** — browser-based Teams-like interface (Flask + Socket.IO)

- **Voice Output** — each agent has a distinct voice via Edge TTS

- **Jira Integration** — fetch tickets directly from Jira, post refinement summaries as comments, and update story points

- **Fibonacci Estimation** — voting on the standard scale (1, 2, 3, 5, 8, 13, 21) with consensus building and re-vote rounds

- **Transcript Saving** — export sessions to JSON for review

## Prerequisites

- Python 3.10+
- A [Groq API key](https://console.groq.com/keys) (free tier works)
- Internet connection
- Audio output device (optional, for voice mode)

## Installation

1. Clone the repository:

```bash
git clone https://github.com/Vinay-1312/AI-Refinment-Session.git
cd AI-Refinment-Session
```

2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Set your Groq API key as an environment variable:

```bash
# Windows (CMD)
set GROQ_API_KEY=your_key_here

# Windows (PowerShell)
$env:GROQ_API_KEY='your_key_here'

# Linux/Mac
export GROQ_API_KEY=your_key_here
```

## Usage

### CLI — Interactive Mode

```bash
python main.py
```

You'll be prompted to enter ticket details interactively.

### CLI — Load from JSON File

```bash
python main.py --file ticket.json
```

Example `ticket.json`:

```json
{
    "id": "PROJ-123",
    "title": "Add OAuth2 authentication",
    "description": "Implement OAuth2 authentication with Google and GitHub providers",
    "acceptance_criteria": "Users can sign in with Google or GitHub, link multiple accounts, and sign out"
}
```

### CLI Options

| Flag | Description |
|------|-------------|
| `--file`, `-f` | Load ticket from a JSON file |
| `--no-voice` | Disable voice output (text-only mode) |
| `--quiet`, `-q` | Minimal output (just the final estimate) |
| `--save`, `-s` | Save transcript to a specified file |
| `--team` | Show agent team info and exit |

### Web UI

```bash
python web_app.py
```

Open [http://localhost:5000](http://localhost:5000) in your browser. The web interface provides a Teams-style video call experience with participant tiles, screen sharing, chat, reactions, and audio playback.

### Jira Integration

Set the required environment variables:

```bash
# Windows (CMD)
set JIRA_SERVER=https://yoursite.atlassian.net
set JIRA_EMAIL=your.email@example.com
set JIRA_API_TOKEN=your_api_token

# Windows (PowerShell)
$env:JIRA_SERVER='https://yoursite.atlassian.net'
$env:JIRA_EMAIL='your.email@example.com'
$env:JIRA_API_TOKEN='your_api_token'

# Linux/Mac
export JIRA_SERVER=https://yoursite.atlassian.net
export JIRA_EMAIL=your.email@example.com
export JIRA_API_TOKEN=your_api_token
```

Then run with Jira flags:

```bash
# Load ticket from Jira
python main.py --jira PROJ-123

# Post refinement summary as a Jira comment
python main.py --jira PROJ-123 --jira-comment

# Update story points on the Jira issue
python main.py --jira PROJ-123 --jira-update-points

# Full integration
python main.py --jira PROJ-123 --jira-comment --jira-update-points
```

## Project Structure

```
refinement/
├── main.py              # CLI entry point
├── web_app.py           # Web UI (Flask + Socket.IO)
├── agents.py            # AI agents with Groq LLM integration
├── session.py           # Refinement session orchestrator
├── voice.py             # Edge TTS voice handler
├── config.py            # Agent configs, voices, prompts
├── jira_client.py       # Jira API client
├── templates/
│   └── index.html       # Web UI template
├── requirements.txt     # Python dependencies
└── README.md
```

## Configuration

Edit `config.py` to customize:

- Agent personalities and system prompts
- Voice assignments (Edge TTS voices)
- Fibonacci scale
- LLM model selection (`deepseek-r1-distill-llama-70b` primary, `llama-3.3-70b-versatile` fallback)
- Rate limiting settings

## Environment Variables

| Variable | Required | Description |
|----------|----------|-------------|
| `GROQ_API_KEY` | Yes | API key from [Groq Console](https://console.groq.com/keys) |
| `JIRA_SERVER` | For Jira | Jira Cloud URL (e.g., `https://yoursite.atlassian.net`) |
| `JIRA_EMAIL` | For Jira | Jira account email |
| `JIRA_API_TOKEN` | For Jira | Jira API token |
| `JIRA_STORY_POINTS_FIELD` | Optional | Custom field ID for story points (auto-discovered if not set) |

**Note:** All credentials are read from environment variables — no API keys are stored in the codebase.

## License

MIT License
