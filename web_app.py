"""
Web-based Teams-like GUI for the Multi-Agent Refinement System.
Opens in browser with a modern video call interface.
"""

import os
import json
import threading
import time
import queue
import asyncio
import uuid
import tempfile
from datetime import datetime
from flask import Flask, render_template, jsonify, request, send_from_directory
from flask_socketio import SocketIO, emit

# Import refinement components
from agents import AgentTeam
from config import FIBONACCI_SCALE, RATE_LIMIT_DELAY, AGENT_VOICES
from collections import Counter

# Try to import edge_tts for voice
try:
    import edge_tts
    VOICE_AVAILABLE = True
except ImportError:
    VOICE_AVAILABLE = False
    print("Warning: edge-tts not installed. Voice disabled.")

app = Flask(__name__)
app.config['SECRET_KEY'] = 'refinement-secret-key'
socketio = SocketIO(app, cors_allowed_origins="*")

# Audio files directory
AUDIO_DIR = os.path.join(tempfile.gettempdir(), "refinement_audio")
os.makedirs(AUDIO_DIR, exist_ok=True)

# Global state
session_state = {
    "running": False,
    "ticket": None,
    "participants": [],
    "messages": [],
    "votes": {},
    "final_estimate": None,
    "phase": "waiting",
    "screen_sharer": None,
}

# Participant data
PARTICIPANTS = {
    "scrum_master": {"name": "Agent 1", "role": "Scrum Master", "initials": "A1", "color": "#7C3AED"},
    "tech_lead": {"name": "Agent 2", "role": "Tech Lead", "initials": "A2", "color": "#2563EB"},
    "senior_dev": {"name": "Agent 3", "role": "Senior Dev", "initials": "A3", "color": "#059669"},
    "qa_engineer": {"name": "Agent 4", "role": "QA Engineer", "initials": "A4", "color": "#D97706"},
    "product_owner": {"name": "Agent 5", "role": "Product Owner", "initials": "A5", "color": "#0891B2"},
}


def emit_update(event, data):
    """Emit update to all connected clients."""
    socketio.emit(event, data)


def generate_audio(text: str, role: str) -> str:
    """Generate TTS audio and return the filename."""
    if not VOICE_AVAILABLE:
        return None

    try:
        voice = AGENT_VOICES.get(role, "en-US-AriaNeural")
        filename = f"{uuid.uuid4().hex}.mp3"
        filepath = os.path.join(AUDIO_DIR, filename)

        async def _generate():
            communicate = edge_tts.Communicate(text, voice)
            await communicate.save(filepath)

        # Run async in new event loop
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(_generate())
        loop.close()

        return filename
    except Exception as e:
        print(f"Audio generation error: {e}")
        return None


def cleanup_old_audio():
    """Remove audio files older than 5 minutes."""
    try:
        now = time.time()
        for f in os.listdir(AUDIO_DIR):
            filepath = os.path.join(AUDIO_DIR, f)
            if os.path.isfile(filepath) and now - os.path.getmtime(filepath) > 300:
                os.remove(filepath)
    except Exception:
        pass


def estimate_speech_duration(text: str) -> float:
    """Estimate how long it takes to speak the text (roughly 180 words per minute)."""
    words = len(text.split())
    # Faster estimate, minimal buffer - audio will queue on client side
    return max(0.5, (words / 180) * 60 * 0.8)  # 80% of estimated time


def add_message(role, content, msg_type="chat", with_audio=True, wait_for_audio=True, vote_points=None):
    """Add a message to the chat."""
    audio_file = None
    audio_duration = 0

    if role and role in PARTICIPANTS:
        sender = PARTICIPANTS[role]
        message = {
            "id": len(session_state["messages"]),
            "sender": sender["name"],
            "role": sender["role"],
            "role_key": role,
            "color": sender["color"],
            "content": content,
            "timestamp": datetime.now().strftime("%H:%M"),
            "type": msg_type,
            "vote_points": vote_points,
        }
        # Generate audio for participant messages
        if with_audio and msg_type == "chat":
            audio_file = generate_audio(content, role)
            if audio_file:
                message["audio"] = f"/audio/{audio_file}"
                audio_duration = estimate_speech_duration(content)
    else:
        message = {
            "id": len(session_state["messages"]),
            "sender": "System",
            "role": "",
            "role_key": None,
            "color": "#6B7280",
            "content": content,
            "timestamp": datetime.now().strftime("%H:%M"),
            "type": "system",
        }

    session_state["messages"].append(message)
    emit_update("new_message", message)

    # Wait for audio to finish before returning (so next message waits)
    if wait_for_audio and audio_duration > 0:
        time.sleep(audio_duration)

    # Cleanup old audio files periodically
    if len(session_state["messages"]) % 10 == 0:
        cleanup_old_audio()

    return message


def set_phase(phase):
    """Update the current phase."""
    session_state["phase"] = phase
    emit_update("phase_change", {"phase": phase})


def set_screen_share(role):
    """Set who is sharing their screen."""
    session_state["screen_sharer"] = role
    emit_update("screen_share", {"role": role, "active": role is not None})


def show_votes(votes):
    """Display voting results."""
    session_state["votes"] = votes
    emit_update("votes", {"votes": votes})


def show_reaction(role, emoji):
    """Show a reaction from a participant."""
    emit_update("reaction", {"role": role, "emoji": emoji})


def run_refinement_session(ticket):
    """Run the refinement session in a background thread."""
    global session_state

    try:
        session_state["running"] = True
        session_state["ticket"] = ticket
        session_state["messages"] = []
        session_state["votes"] = {}
        session_state["final_estimate"] = None

        # Check API key
        if not os.environ.get("GROQ_API_KEY"):
            add_message(None, "Error: GROQ_API_KEY not set", "error")
            session_state["running"] = False
            return

        team = AgentTeam()

        # Phase 1: Participants join
        set_phase("joining")
        add_message(None, "Meeting started", wait_for_audio=False)
        time.sleep(0.3)

        for role, p in PARTICIPANTS.items():
            add_message(None, f"{p['name']} ({p['role']}) joined the meeting", wait_for_audio=False)
            emit_update("participant_joined", {"role": role})
            time.sleep(0.15)

        time.sleep(0.3)

        # Phase 2: Screen sharing
        set_phase("screen_share")
        set_screen_share("scrum_master")

        scrum_master = team.get_agent("scrum_master")

        share_prompt = """You're on a video call starting a refinement session.
Say you're sharing your screen to show the ticket. Keep it brief - 1 sentence."""

        share_response = scrum_master.respond(share_prompt)
        add_message("scrum_master", share_response)

        add_message(None, "Agent 1 is now sharing their screen", wait_for_audio=False)
        emit_update("show_ticket", ticket)

        # Confirm visibility
        confirm_prompt = "Ask briefly if everyone can see the ticket. Just a few words."
        confirm_response = scrum_master.respond(confirm_prompt)
        add_message("scrum_master", confirm_response)

        # Someone confirms
        import random
        confirmer = random.choice(["tech_lead", "senior_dev", "qa_engineer", "product_owner"])
        show_reaction(confirmer, "👍")
        confirmer_agent = team.get_agent(confirmer)
        see_response = confirmer_agent.respond("Confirm you can see the shared screen in 2-4 words.")
        add_message(confirmer, see_response)

        # Phase 3: Walkthrough
        set_phase("walkthrough")

        walkthrough_prompt = f"""Walk through this ticket for the team:
Title: {ticket.get('title', '')}
Description: {ticket.get('description', '')}
Acceptance Criteria: {ticket.get('acceptance_criteria', '')}

Summarize it in 2-3 sentences. Reference the screen."""

        walkthrough_response = scrum_master.respond(walkthrough_prompt)
        add_message("scrum_master", walkthrough_response)

        # Phase 4: Initial reactions
        set_phase("discussion")

        invite_prompt = "Ask for initial thoughts briefly - 'What do you all think?'"
        invite_response = scrum_master.respond(invite_prompt)
        add_message("scrum_master", invite_response)

        remaining_roles = [r for r in PARTICIPANTS.keys() if r != "scrum_master"]
        random.shuffle(remaining_roles)

        base_prompt = f"""You're on a video call. The ticket is:
Title: {ticket.get('title', '')}
Description: {ticket.get('description', '')}
AC: {ticket.get('acceptance_criteria', '')}

Share your initial reaction from your expertise. 2-3 sentences."""

        for role in remaining_roles:
            agent = team.get_agent(role)
            response = agent.respond(base_prompt)
            add_message(role, response)

        # Phase 5: Discussion
        add_message(None, "Team discussion in progress...", wait_for_audio=False)

        speak_counts = {role: 0 for role in PARTICIPANTS.keys()}
        last_speakers = []
        transcript = []

        for i in range(4):
            exclude = last_speakers[-2:] if len(last_speakers) >= 2 else last_speakers
            available = [r for r in PARTICIPANTS.keys() if r not in exclude]
            if not available:
                available = list(PARTICIPANTS.keys())

            weights = [1.0 / (speak_counts[r] + 1) for r in available]
            total = sum(weights)
            weights = [w / total for w in weights]

            role = random.choices(available, weights=weights, k=1)[0]
            speak_counts[role] += 1
            last_speakers.append(role)

            agent = team.get_agent(role)
            recent = "\n".join(transcript[-3:]) if transcript else "Discussion just started."

            prompt = f"""You're on a video call discussing a ticket. Recent conversation:
{recent}

Respond naturally - agree, disagree, or add perspective. 2 sentences max."""

            response = agent.respond(prompt)
            transcript.append(f"{PARTICIPANTS[role]['name']}: {response}")

            if random.random() < 0.3:
                other = random.choice([r for r in PARTICIPANTS.keys() if r != role])
                show_reaction(other, random.choice(["👍", "💭", "👀"]))

            add_message(role, response)

        # Phase 6: Voting
        set_phase("voting")
        add_message(None, "📊 Voting started", wait_for_audio=False)

        call_prompt = "Ask everyone to vote on story points using Fibonacci scale. Keep it brief."
        call_response = scrum_master.respond(call_prompt)
        add_message("scrum_master", call_response)

        voting_roles = ["tech_lead", "senior_dev", "qa_engineer"]
        recent_context = "\n".join(transcript[-4:])

        # Each agent gets a slightly different prompt to encourage varied votes
        vote_prompts = {}
        perspectives = {
            "tech_lead": "Focus on architectural complexity and technical debt. If you see hidden complexity others might miss, vote higher.",
            "senior_dev": "Focus on implementation effort and edge cases. Be pragmatic about the actual coding work.",
            "qa_engineer": "Focus on testing effort and quality risks. Consider test automation needs.",
        }

        for role in voting_roles:
            vote_prompts[role] = f"""Vote on story points for the discussed ticket.
Recent discussion:
{recent_context}

{perspectives[role]}

You MUST vote using Fibonacci scale: 1, 2, 3, 5, 8, 13, or 21.
Start your response with "I vote [NUMBER] points" then give a brief reason.
Keep it to 1-2 sentences total. Be honest about your perspective - it's okay to disagree with others."""

        add_message(None, "Waiting for votes...", wait_for_audio=False)

        votes = team.parallel_vote(vote_prompts)

        # Let each agent announce their vote one by one
        vote_results = {}
        for role, (pts, justification) in votes.items():
            vote_results[role] = pts
            # Include vote in message so it shows after audio plays
            add_message(role, justification, vote_points=pts)

        # Check consensus
        point_values = [v[0] for v in votes.values()]
        vote_counts = Counter(point_values)
        unique_values = set(point_values)

        has_consensus = False
        estimate = 0
        consensus_type = ""

        if len(unique_values) == 1:
            has_consensus = True
            estimate = point_values[0]
            consensus_type = "unanimous"
        elif len(unique_values) == 2:
            sorted_vals = sorted(unique_values)
            idx1 = FIBONACCI_SCALE.index(sorted_vals[0]) if sorted_vals[0] in FIBONACCI_SCALE else -1
            idx2 = FIBONACCI_SCALE.index(sorted_vals[1]) if sorted_vals[1] in FIBONACCI_SCALE else -1

            if idx1 >= 0 and idx2 >= 0 and abs(idx1 - idx2) == 1:
                majority_value, majority_count = vote_counts.most_common(1)[0]
                if majority_count > len(point_values) / 2:
                    has_consensus = True
                    estimate = majority_value
                    consensus_type = f"majority ({majority_count}/{len(point_values)})"

        if not has_consensus:
            estimate = sorted(point_values)[len(point_values) // 2]
            consensus_type = "median"

        # Phase 7: Conclusion - Scrum Master speaks last
        set_phase("complete")
        set_screen_share(None)
        add_message(None, "Agent 1 stopped sharing", wait_for_audio=False)

        session_state["final_estimate"] = estimate

        conclusion_prompt = f"""Wrap up the call. Team agreed on {estimate} points ({consensus_type}).
Announce the estimate and thank everyone briefly. 1-2 sentences."""

        conclusion_response = scrum_master.respond(conclusion_prompt)
        # Scrum master's final message - after this audio plays, show results
        add_message("scrum_master", conclusion_response, msg_type="conclusion")

        # Goodbye reactions
        for role in random.sample(list(PARTICIPANTS.keys()), 3):
            show_reaction(role, random.choice(["👋", "✅", "🎉"]))

        add_message(None, "Meeting ended", wait_for_audio=False)

        # Send final result after scrum master finishes (client will queue this)
        emit_update("final_result", {
            "estimate": estimate,
            "consensus_type": consensus_type,
            "votes": vote_results
        })

    except Exception as e:
        add_message(None, f"Error: {str(e)}", "error")
    finally:
        session_state["running"] = False


@app.route('/')
def index():
    """Render the main page."""
    return render_template('index.html', participants=PARTICIPANTS)


@app.route('/audio/<filename>')
def serve_audio(filename):
    """Serve generated audio files."""
    return send_from_directory(AUDIO_DIR, filename)


@app.route('/api/state')
def get_state():
    """Get current session state."""
    return jsonify(session_state)


@app.route('/api/reset', methods=['POST'])
def reset_session():
    """Force reset the session state."""
    global session_state
    session_state = {
        "running": False,
        "ticket": None,
        "participants": [],
        "messages": [],
        "votes": {},
        "final_estimate": None,
        "phase": "waiting",
        "screen_sharer": None,
    }
    return jsonify({"status": "reset"})


@app.route('/api/start', methods=['POST'])
def start_session():
    """Start a new refinement session."""
    if session_state["running"]:
        return jsonify({"error": "Session already running"}), 400

    data = request.json
    ticket = {
        "id": data.get("id", "TICKET-001"),
        "title": data.get("title", ""),
        "description": data.get("description", ""),
        "acceptance_criteria": data.get("acceptance_criteria", ""),
    }

    if not ticket["title"]:
        return jsonify({"error": "Title is required"}), 400

    # Start session in background thread
    thread = threading.Thread(target=run_refinement_session, args=(ticket,))
    thread.daemon = True
    thread.start()

    return jsonify({"status": "started"})


@socketio.on('connect')
def handle_connect():
    """Handle client connection."""
    emit('state', session_state)


if __name__ == '__main__':
    print("\n" + "="*60)
    print("  Teams-Style Refinement UI")
    print("="*60)
    print("\n  Open in your browser: http://localhost:5000")
    print("\n  Press Ctrl+C to stop\n")
    socketio.run(app, debug=False, port=5000, allow_unsafe_werkzeug=True)
