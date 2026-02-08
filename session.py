"""
Refinement session orchestrator - Teams Call Simulation.
Simulates a realistic Teams/video call where someone shares the ticket on screen.
"""

import json
import time
import random
from datetime import datetime
from typing import Optional
from collections import Counter

from config import (
    PHASE_PROMPTS,
    FIBONACCI_SCALE,
    RATE_LIMIT_DELAY,
    AGENT_COLORS,
    RESET_COLOR,
    BOLD,
)
from agents import AgentTeam
from voice import VoiceHandler


# Teams call UI colors
TEAMS_PURPLE = "\033[38;5;99m"
TEAMS_GRAY = "\033[38;5;245m"
TEAMS_GREEN = "\033[38;5;78m"
TEAMS_BLUE = "\033[38;5;39m"
TEAMS_DARK = "\033[38;5;236m"
DIM = "\033[2m"
BG_DARK = "\033[48;5;236m"
BG_BLUE = "\033[48;5;24m"


class RefinementSession:
    """Orchestrates a Teams-style refinement call with screen sharing."""

    # Participant info with initials and colors for video grid
    PARTICIPANTS = {
        "scrum_master": {"name": "Sarah", "initials": "SM", "color": "\033[48;5;127m", "role": "Scrum Master"},
        "tech_lead": {"name": "Marcus", "initials": "MT", "color": "\033[48;5;33m", "role": "Tech Lead"},
        "senior_dev": {"name": "Alex", "initials": "AD", "color": "\033[48;5;34m", "role": "Senior Dev"},
        "qa_engineer": {"name": "Jordan", "initials": "JQ", "color": "\033[48;5;172m", "role": "QA Engineer"},
        "product_owner": {"name": "Taylor", "initials": "TP", "color": "\033[48;5;37m", "role": "Product Owner"},
    }

    def __init__(self, use_voice: bool = True, verbose: bool = True):
        self.team = AgentTeam()
        self.voice = VoiceHandler(enabled=use_voice)
        self.verbose = verbose
        self.transcript = []
        self.current_ticket = None
        self.last_speaker = None
        self.last_message = ""
        self.screen_sharer = None
        self.active_speaker = None
        self.raised_hands = set()
        self.reactions = {}  # role -> reaction emoji

    def _print(self, message: str, end: str = "\n") -> None:
        if self.verbose:
            print(message, end=end)

    def _clear_line(self) -> None:
        """Clear current line."""
        self._print("\033[2K\r", end="")

    def _print_teams_header(self) -> None:
        """Print Teams call header bar."""
        self._print(f"""
{BG_DARK}                                                                              {RESET_COLOR}
{BG_DARK}  {TEAMS_PURPLE}{BOLD}⬤ Teams{RESET_COLOR}{BG_DARK}   Sprint Refinement Meeting                    {TEAMS_GRAY}🎤 📹 🖥️ ⋮{RESET_COLOR}{BG_DARK}  {RESET_COLOR}
{BG_DARK}                                                                              {RESET_COLOR}
""")

    def _print_participant_grid(self, speaking: str = None, highlight_votes: dict = None) -> None:
        """Print video call participant grid."""
        self._print("")

        # Top row: 3 participants
        top_row = ["scrum_master", "tech_lead", "senior_dev"]
        # Bottom row: 2 participants + shared content space
        bottom_row = ["qa_engineer", "product_owner"]

        def make_tile(role: str, width: int = 22) -> list:
            """Create a participant tile."""
            p = self.PARTICIPANTS[role]
            is_speaking = role == speaking
            has_reaction = role in self.reactions
            vote = highlight_votes.get(role) if highlight_votes else None

            # Border color based on state
            if is_speaking:
                border = TEAMS_GREEN
                indicator = "🎤"
            elif role == self.screen_sharer:
                border = TEAMS_BLUE
                indicator = "🖥️"
            else:
                border = TEAMS_DARK
                indicator = " "

            # Build tile lines
            lines = []
            lines.append(f"{border}┌{'─' * (width-2)}┐{RESET_COLOR}")
            lines.append(f"{border}│{RESET_COLOR}{p['color']}  {BOLD}{p['initials']}{RESET_COLOR}{'  ' * ((width-8)//2)}{indicator} {border}│{RESET_COLOR}")
            lines.append(f"{border}│{RESET_COLOR}  {p['name']:<{width-6}}  {border}│{RESET_COLOR}")

            # Show vote or reaction
            if vote:
                lines.append(f"{border}│{RESET_COLOR}  {TEAMS_GREEN}{BOLD}{vote} pts{RESET_COLOR}{'  ' * ((width-12)//2)}    {border}│{RESET_COLOR}")
            elif has_reaction:
                lines.append(f"{border}│{RESET_COLOR}  {self.reactions[role]}{'  ' * ((width-8)//2)}    {border}│{RESET_COLOR}")
            else:
                lines.append(f"{border}│{RESET_COLOR}{' ' * (width-2)}{border}│{RESET_COLOR}")

            lines.append(f"{border}│{RESET_COLOR}  {DIM}{p['role']:<{width-6}}{RESET_COLOR}  {border}│{RESET_COLOR}")
            lines.append(f"{border}└{'─' * (width-2)}┘{RESET_COLOR}")
            return lines

        # Print top row
        tiles_top = [make_tile(role) for role in top_row]
        for i in range(len(tiles_top[0])):
            self._print("  " + "  ".join(tile[i] for tile in tiles_top))

        # Print bottom row
        tiles_bottom = [make_tile(role) for role in bottom_row]
        for i in range(len(tiles_bottom[0])):
            self._print("  " + "  ".join(tile[i] for tile in tiles_bottom))

        self._print("")

    def _print_call_controls(self) -> None:
        """Print call control bar."""
        self._print(f"""
{BG_DARK}                                                                              {RESET_COLOR}
{BG_DARK}        {TEAMS_GRAY}🎤 Mute{RESET_COLOR}{BG_DARK}    {TEAMS_GRAY}📹 Camera{RESET_COLOR}{BG_DARK}    {TEAMS_BLUE}🖥️ Share{RESET_COLOR}{BG_DARK}    {TEAMS_GRAY}✋ Raise{RESET_COLOR}{BG_DARK}    🔴 Leave    {RESET_COLOR}
{BG_DARK}                                                                              {RESET_COLOR}
""")

    def _print_shared_screen(self, ticket: dict) -> None:
        """Print the ticket as shared screen content."""
        ticket_id = ticket.get('id', 'N/A')
        title = ticket.get('title', 'Untitled')
        description = ticket.get('description', 'No description')
        ac = ticket.get('acceptance_criteria', 'None specified')
        jira_url = ticket.get('jira_url', '')

        if len(description) > 250:
            description = description[:250] + "..."
        if len(ac) > 150:
            ac = ac[:150] + "..."

        self._print(f"""
{TEAMS_BLUE}╔═══════════════════════════════════════════════════════════════════════════╗
║ {BOLD}🖥️  SCREEN SHARE: {self.screen_sharer or 'Presenter'}{RESET_COLOR}{TEAMS_BLUE}                                        ║
╠═══════════════════════════════════════════════════════════════════════════╣{RESET_COLOR}
║                                                                           ║
║   {BOLD}🎫 {ticket_id}{RESET_COLOR}                                                            ║
║   {BOLD}{title[:60]:<60}{RESET_COLOR}     ║
║                                                                           ║
║   {TEAMS_GRAY}Description:{RESET_COLOR}                                                        ║
║   {description[:70]:<70} ║""")

        # Handle multi-line description
        if len(description) > 70:
            self._print(f"║   {description[70:140]:<70} ║")

        self._print(f"""║                                                                           ║
║   {TEAMS_GRAY}Acceptance Criteria:{RESET_COLOR}                                                ║
║   {ac[:70]:<70} ║""")

        if jira_url:
            self._print(f"║                                                                           ║")
            self._print(f"║   {DIM}🔗 {jira_url[:65]:<65}{RESET_COLOR}     ║")

        self._print(f"""║                                                                           ║
{TEAMS_BLUE}╚═══════════════════════════════════════════════════════════════════════════╝{RESET_COLOR}
""")

    def _print_chat_message(self, role: str, message: str, is_system: bool = False) -> None:
        """Print a chat/speech message in Teams style."""
        if is_system:
            self._print(f"  {TEAMS_GRAY}ℹ️  {message}{RESET_COLOR}")
            return

        p = self.PARTICIPANTS.get(role, {"name": "Unknown", "color": TEAMS_GRAY})
        timestamp = datetime.now().strftime("%H:%M")

        # Truncate very long messages for display
        display_msg = message if len(message) <= 200 else message[:200] + "..."

        self._print(f"""
  {p['color']}  {RESET_COLOR} {BOLD}{p['name']}{RESET_COLOR} {TEAMS_GRAY}{timestamp}{RESET_COLOR}
     {display_msg}
""")

    def _print_voting_results(self, votes: dict, title: str = "VOTES") -> None:
        """Print voting results in a visual format."""
        self._print(f"""
{TEAMS_PURPLE}┌─────────────────────────────────────────────────────────────┐
│  {BOLD}📊 {title}{RESET_COLOR}{TEAMS_PURPLE}                                                    │
├─────────────────────────────────────────────────────────────┤{RESET_COLOR}""")

        for role, (points, _) in votes.items():
            p = self.PARTICIPANTS[role]
            bar = "█" * points + "░" * (21 - points)
            self._print(f"│  {p['color']}  {RESET_COLOR} {p['name']:<10}  {TEAMS_GREEN}{BOLD}{points:>2}{RESET_COLOR} pts  {TEAMS_BLUE}{bar[:21]}{RESET_COLOR}  │")

        self._print(f"{TEAMS_PURPLE}└─────────────────────────────────────────────────────────────┘{RESET_COLOR}\n")

    def _show_reaction(self, role: str, reaction: str) -> None:
        """Show a reaction from a participant."""
        self.reactions[role] = reaction
        p = self.PARTICIPANTS[role]
        self._print(f"  {TEAMS_GRAY}{p['name']} reacted {reaction}{RESET_COLOR}")

    def _clear_reactions(self) -> None:
        """Clear all reactions."""
        self.reactions = {}

    def _log_transcript(self, phase: str, role: str, content: str) -> None:
        self.transcript.append({
            "timestamp": datetime.now().isoformat(),
            "phase": phase,
            "role": role,
            "agent_name": self.team.get_agent(role).name if role != "system" else "System",
            "content": content,
        })

    def _speak_response(self, role: str, response: str) -> None:
        """Output a response with voice and visual."""
        self.active_speaker = role

        # Show as chat message
        self._print_chat_message(role, response)

        # Play voice
        self.voice.speak(response, role)

        self.last_speaker = role
        self.last_message = response
        self.active_speaker = None

    def _get_recent_context(self, num_entries: int = 5) -> str:
        recent = self.transcript[-num_entries:] if len(self.transcript) >= num_entries else self.transcript
        parts = []
        for entry in recent:
            if entry["role"] != "system":
                parts.append(f"{entry['agent_name']}: {entry['content']}")
        return "\n\n".join(parts)

    def _build_contextual_prompt(self, base_prompt: str, role: str) -> str:
        if self.last_speaker and self.last_speaker != role:
            last_agent = self.team.get_agent(self.last_speaker)
            context = f"\n\n{last_agent.name} just said: \"{self.last_message}\"\n\nRespond naturally."
            return base_prompt + context
        return base_prompt

    def _simulate_call_start(self) -> None:
        """Simulate the call starting with participants joining."""
        self._print_teams_header()
        self._print_chat_message(None, "Meeting started", is_system=True)
        time.sleep(0.3)

        # Participants join
        roles = list(self.PARTICIPANTS.keys())
        random.shuffle(roles)

        for role in roles:
            p = self.PARTICIPANTS[role]
            self._print_chat_message(None, f"{p['name']} ({p['role']}) joined", is_system=True)
            time.sleep(0.2)

        self._print("")
        self._print_participant_grid()
        self._print_call_controls()
        time.sleep(0.5)

    def _phase_screen_share(self, ticket: dict) -> None:
        """Scrum Master shares screen with the ticket."""
        self._print_chat_message(None, "─" * 50, is_system=True)

        scrum_master = self.team.get_agent("scrum_master")
        self.screen_sharer = "Sarah"

        share_prompt = """You're on a video call starting a refinement session.
Say you're going to share your screen to show the ticket. Keep it casual and brief - 1 sentence.
Example: "Let me share my screen real quick and pull up the ticket." """

        share_response = scrum_master.respond(share_prompt)
        self._speak_response("scrum_master", share_response)
        self._log_transcript("screen_share", "scrum_master", share_response)
        time.sleep(1)

        # Show screen share
        self._print_chat_message(None, "Sarah started screen sharing", is_system=True)
        self._print_shared_screen(ticket)
        time.sleep(RATE_LIMIT_DELAY)

        # Confirm visibility
        confirm_prompt = """You just shared your screen showing a Jira ticket.
Ask if everyone can see it. Keep it super brief - just a few words like "Can everyone see this?" """

        confirm_response = scrum_master.respond(confirm_prompt)
        self._speak_response("scrum_master", confirm_response)
        self._log_transcript("screen_share", "scrum_master", confirm_response)
        time.sleep(RATE_LIMIT_DELAY)

        # Someone confirms with thumbs up
        confirmer = random.choice(["tech_lead", "senior_dev", "qa_engineer", "product_owner"])
        self._show_reaction(confirmer, "👍")

        confirmer_agent = self.team.get_agent(confirmer)
        see_prompt = """Someone shared their screen. Confirm you can see it in 2-4 words like "Yep, looks good" or "All good". """
        see_response = confirmer_agent.respond(see_prompt)
        self._speak_response(confirmer, see_response)
        self._log_transcript("screen_share", confirmer, see_response)
        time.sleep(RATE_LIMIT_DELAY)
        self._clear_reactions()

    def _phase_walkthrough(self, ticket: dict) -> None:
        """Walk through the ticket details."""
        scrum_master = self.team.get_agent("scrum_master")

        walkthrough_prompt = f"""You're sharing your screen on a video call showing this ticket:

Title: {ticket.get('title', '')}
Description: {ticket.get('description', '')}
Acceptance Criteria: {ticket.get('acceptance_criteria', '')}

Walk through what this ticket is about for the team. Reference the screen ("As you can see...", "Looking at the AC here...").
Keep it to 2-3 sentences - brief but informative."""

        walkthrough_response = scrum_master.respond(walkthrough_prompt)
        self._speak_response("scrum_master", walkthrough_response)
        self._log_transcript("walkthrough", "scrum_master", walkthrough_response)
        time.sleep(RATE_LIMIT_DELAY)

    def _phase_initial_reactions(self, ticket: dict) -> None:
        """Team shares initial thoughts."""
        self._print_chat_message(None, "─" * 50, is_system=True)

        scrum_master = self.team.get_agent("scrum_master")

        invite_prompt = """You walked through the ticket. Ask for initial thoughts.
Keep it brief - "What do you all think?" or "Initial thoughts?" """

        invite_response = scrum_master.respond(invite_prompt)
        self._speak_response("scrum_master", invite_response)
        self._log_transcript("initial_reactions", "scrum_master", invite_response)
        time.sleep(RATE_LIMIT_DELAY)

        # Team reacts
        remaining_roles = [r for r in self.PARTICIPANTS.keys() if r != "scrum_master"]
        random.shuffle(remaining_roles)

        base_prompt = f"""You're on a video call. The ticket on screen is:

Title: {ticket.get('title', '')}
Description: {ticket.get('description', '')}
Acceptance Criteria: {ticket.get('acceptance_criteria', '')}

Share your initial reaction from your expertise. Be conversational like on a real call.
Keep it to 2-3 sentences."""

        for role in remaining_roles:
            agent = self.team.get_agent(role)
            prompt = self._build_contextual_prompt(base_prompt, role)
            response = agent.respond(prompt)
            self._speak_response(role, response)
            self._log_transcript("initial_reactions", role, response)
            time.sleep(RATE_LIMIT_DELAY)

    def _phase_discussion(self, num_exchanges: int = 5) -> None:
        """Natural discussion phase."""
        self._print_chat_message(None, "─" * 50, is_system=True)

        speak_counts = {role: 0 for role in self.PARTICIPANTS.keys()}
        last_two_speakers = []

        call_phrases = [
            "Actually, quick point -",
            "Yeah, and to add -",
            "Mm-hmm, also -",
            "Right, and -",
            "Building on that -",
            "One thing though -",
        ]

        for i in range(num_exchanges):
            exclude = last_two_speakers[-2:] if len(last_two_speakers) >= 2 else last_two_speakers
            available = [r for r in self.PARTICIPANTS.keys() if r not in exclude]
            if not available:
                available = list(self.PARTICIPANTS.keys())

            weights = [1.0 / (speak_counts[r] + 1) for r in available]
            total = sum(weights)
            weights = [w / total for w in weights]

            role = random.choices(available, weights=weights, k=1)[0]
            speak_counts[role] += 1
            last_two_speakers.append(role)

            agent = self.team.get_agent(role)
            recent_context = self._get_recent_context(4)

            interjection = ""
            if random.random() < 0.3:
                interjection = f"Start with something like '{random.choice(call_phrases)}'. "

            if role == "scrum_master":
                prompt = f"""{interjection}You're facilitating. Recent conversation:

{recent_context}

Keep discussion moving - summarize, ask a question, or clarify. 1-2 sentences max."""
            else:
                prompt = f"""{interjection}You're on a video call. Recent conversation:

{recent_context}

Respond naturally - agree, disagree, question, or add perspective. 2 sentences max."""

            response = agent.respond(prompt)

            # Occasionally show a reaction from another participant
            if random.random() < 0.2:
                other = random.choice([r for r in self.PARTICIPANTS.keys() if r != role])
                self._show_reaction(other, random.choice(["👍", "💭", "👀"]))

            self._speak_response(role, response)
            self._log_transcript("discussion", role, response)
            self._clear_reactions()
            time.sleep(RATE_LIMIT_DELAY)

    def _phase_voting(self) -> dict[str, tuple[int, str]]:
        """Voting phase."""
        self._print_chat_message(None, "─" * 50, is_system=True)
        self._print_chat_message(None, "📊 Voting started", is_system=True)

        scrum_master = self.team.get_agent("scrum_master")

        call_prompt = """Time to vote on story points. Ask everyone to vote using Fibonacci scale.
Keep it casual - "Alright, let's vote" or "Time for planning poker". 1 sentence."""

        call_response = scrum_master.respond(call_prompt)
        self._speak_response("scrum_master", call_response)
        self._log_transcript("voting", "scrum_master", call_response)
        time.sleep(RATE_LIMIT_DELAY)

        voting_roles = ["tech_lead", "senior_dev", "qa_engineer"]
        recent_context = self._get_recent_context(6)

        prompt = f"""You're voting on story points for the ticket discussed.

Recent discussion:
{recent_context}

Give your estimate (Fibonacci: 1, 2, 3, 5, 8, 13, 21).
Say something like "I'm going with [NUMBER]" and a brief reason.
Keep it to 1-2 sentences. You MUST pick from: 1, 2, 3, 5, 8, 13, or 21."""

        vote_prompts = {role: prompt for role in voting_roles}

        self._print_chat_message(None, "Waiting for votes...", is_system=True)
        time.sleep(1)

        votes = self.team.parallel_vote(vote_prompts)

        # Show results
        self._print_voting_results(votes)

        # Show participant grid with votes
        vote_display = {role: pts for role, (pts, _) in votes.items()}
        self._print_participant_grid(highlight_votes=vote_display)

        # Scrum Master reacts
        votes_summary = "\n".join(f"{self.PARTICIPANTS[r]['name']}: {p} pts" for r, (p, _) in votes.items())
        reveal_prompt = f"""The votes are in:
{votes_summary}

React briefly - are they aligned? Different? 1 sentence like "Okay, we've got..." """

        reveal = scrum_master.respond(reveal_prompt)
        self._speak_response("scrum_master", reveal)
        self._log_transcript("voting", "scrum_master", reveal)

        # Brief explanations
        self._print_chat_message(None, "Quick explanations...", is_system=True)
        random.shuffle(voting_roles)

        for role in voting_roles:
            points, justification = votes[role]
            self._speak_response(role, justification)
            self._log_transcript("voting", role, justification)
            time.sleep(RATE_LIMIT_DELAY)

        return votes

    def _check_consensus(self, votes: dict[str, tuple[int, str]]) -> tuple[bool, int, str]:
        point_values = [v[0] for v in votes.values()]
        vote_counts = Counter(point_values)
        unique_values = set(point_values)

        if len(unique_values) == 1:
            return True, point_values[0], "unanimous"

        if len(unique_values) == 2:
            sorted_vals = sorted(unique_values)
            idx1 = FIBONACCI_SCALE.index(sorted_vals[0]) if sorted_vals[0] in FIBONACCI_SCALE else -1
            idx2 = FIBONACCI_SCALE.index(sorted_vals[1]) if sorted_vals[1] in FIBONACCI_SCALE else -1

            if idx1 >= 0 and idx2 >= 0 and abs(idx1 - idx2) == 1:
                majority_value, majority_count = vote_counts.most_common(1)[0]
                if majority_count > len(point_values) / 2:
                    return True, majority_value, f"majority ({majority_count}/{len(point_values)})"

        return False, 0, "no consensus"

    def _phase_revote(self, votes: dict[str, tuple[int, str]]) -> dict[str, tuple[int, str]]:
        """Re-vote after discussion."""
        self._print_chat_message(None, "─" * 50, is_system=True)
        self._print_chat_message(None, "🔄 Re-vote discussion", is_system=True)

        votes_summary = "\n".join(f"{self.PARTICIPANTS[r]['name']}: {p} pts" for r, (p, _) in votes.items())

        scrum_master = self.team.get_agent("scrum_master")
        facilitation = scrum_master.respond(
            f"""Votes were split:
{votes_summary}

Ask the high and low voters to explain. Keep it brief - 1 sentence."""
        )
        self._speak_response("scrum_master", facilitation)
        self._log_transcript("revote_discussion", "scrum_master", facilitation)
        time.sleep(RATE_LIMIT_DELAY)

        sorted_votes = sorted(votes.items(), key=lambda x: x[1][0])
        low_voter = sorted_votes[0][0]
        high_voter = sorted_votes[-1][0]

        # Low voter explains
        low_agent = self.team.get_agent(low_voter)
        low_prompt = f"""You voted {votes[low_voter][0]} points (lowest). Explain briefly why you think it's simpler. 2 sentences."""
        low_response = low_agent.respond(low_prompt)
        self._speak_response(low_voter, low_response)
        self._log_transcript("revote_discussion", low_voter, low_response)
        time.sleep(RATE_LIMIT_DELAY)

        # High voter explains
        if high_voter != low_voter:
            high_agent = self.team.get_agent(high_voter)
            high_prompt = f"""You voted {votes[high_voter][0]} points (highest). Explain the complexity you see. 2 sentences."""
            high_response = high_agent.respond(high_prompt)
            self._speak_response(high_voter, high_response)
            self._log_transcript("revote_discussion", high_voter, high_response)
            time.sleep(RATE_LIMIT_DELAY)

        # Call for revote
        summary = scrum_master.respond("Ask everyone to revote after hearing the discussion. Keep it brief.")
        self._speak_response("scrum_master", summary)
        self._log_transcript("revote_discussion", "scrum_master", summary)
        time.sleep(RATE_LIMIT_DELAY)

        # Revote
        recent_context = self._get_recent_context(6)
        voting_roles = ["tech_lead", "senior_dev", "qa_engineer"]

        prompt = f"""Revoting after discussion:

{recent_context}

Changed your mind or sticking with your vote? Give your estimate (1, 2, 3, 5, 8, 13, 21).
Say "I'll stick with X" or "I'm changing to X" with brief reason. 1-2 sentences."""

        vote_prompts = {role: prompt for role in voting_roles}

        self._print_chat_message(None, "Revoting...", is_system=True)

        new_votes = self.team.parallel_vote(vote_prompts)

        # Show new results
        self._print_voting_results(new_votes, "NEW VOTES")

        # Note changes
        for role, (new_pts, _) in new_votes.items():
            old_pts = votes[role][0]
            if new_pts != old_pts:
                self._print_chat_message(None, f"{self.PARTICIPANTS[role]['name']} changed: {old_pts} → {new_pts}", is_system=True)

        time.sleep(RATE_LIMIT_DELAY)

        reveal = scrum_master.respond(f"React to the new votes briefly - 1 sentence.")
        self._speak_response("scrum_master", reveal)
        self._log_transcript("revote", "scrum_master", reveal)

        for role in voting_roles:
            points, justification = new_votes[role]
            self._speak_response(role, justification)
            self._log_transcript("revote", role, justification)
            time.sleep(RATE_LIMIT_DELAY)

        return new_votes

    def _phase_conclusion(self, estimate: int, consensus_type: str) -> None:
        """Wrap up the call."""
        self._print_chat_message(None, "─" * 50, is_system=True)

        # Stop screen share
        self._print_chat_message(None, "Sarah stopped screen sharing", is_system=True)
        self.screen_sharer = None

        scrum_master = self.team.get_agent("scrum_master")
        conclusion_prompt = f"""Wrapping up the call. Team agreed on {estimate} story points ({consensus_type}).
Announce the final estimate and thank everyone briefly. 1-2 sentences."""

        conclusion = scrum_master.respond(conclusion_prompt)
        self._speak_response("scrum_master", conclusion)
        self._log_transcript("conclusion", "scrum_master", conclusion)

        # Final result banner
        self._print(f"""
{TEAMS_GREEN}╔═══════════════════════════════════════════════════════════════════════════╗
║                                                                           ║
║   {BOLD}✅ FINAL ESTIMATE: {estimate} STORY POINTS{RESET_COLOR}{TEAMS_GREEN}                                    ║
║   {DIM}Consensus: {consensus_type}{RESET_COLOR}{TEAMS_GREEN}                                                     ║
║                                                                           ║
╚═══════════════════════════════════════════════════════════════════════════╝{RESET_COLOR}
""")

        # Show goodbye reactions
        for role in random.sample(list(self.PARTICIPANTS.keys()), 3):
            self._show_reaction(role, random.choice(["👋", "✅", "🎉"]))

    def run_session(self, ticket: dict, max_revotes: int = 2) -> dict:
        """Run a complete Teams-style refinement session."""
        self.current_ticket = ticket
        self.transcript = []
        self.last_speaker = None
        self.last_message = ""
        self.team.clear_all_history()

        start_time = datetime.now()

        # Call phases
        self._simulate_call_start()
        self._phase_screen_share(ticket)
        self._phase_walkthrough(ticket)
        self._phase_initial_reactions(ticket)
        self._phase_discussion(num_exchanges=5)

        votes = self._phase_voting()
        has_consensus, estimate, consensus_type = self._check_consensus(votes)

        revote_count = 0
        while not has_consensus and revote_count < max_revotes:
            revote_count += 1
            self._print_chat_message(None, f"Re-vote round {revote_count}", is_system=True)
            votes = self._phase_revote(votes)
            has_consensus, estimate, consensus_type = self._check_consensus(votes)

        if not has_consensus:
            point_values = sorted([v[0] for v in votes.values()])
            estimate = point_values[len(point_values) // 2]
            consensus_type = "median"

        self._phase_conclusion(estimate, consensus_type)

        end_time = datetime.now()
        duration = int((end_time - start_time).total_seconds())

        self._print_chat_message(None, f"Call ended • Duration: {duration // 60}m {duration % 60}s", is_system=True)
        self._print_call_controls()

        return {
            "ticket": ticket,
            "estimate": estimate,
            "consensus_type": consensus_type,
            "final_votes": {role: pts for role, (pts, _) in votes.items()},
            "transcript": self.transcript,
            "session_metadata": {
                "start_time": start_time.isoformat(),
                "end_time": end_time.isoformat(),
                "duration_seconds": duration,
                "revote_rounds": revote_count,
            },
        }

    def save_transcript(self, result: dict, filename: Optional[str] = None) -> str:
        if filename is None:
            ticket_id = result["ticket"].get("id", "unknown").replace(" ", "_")
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"refinement_{ticket_id}_{timestamp}.json"

        with open(filename, "w", encoding="utf-8") as f:
            json.dump(result, f, indent=2, ensure_ascii=False)

        self._print(f"Transcript saved to: {filename}")
        return filename

    def cleanup(self) -> None:
        self.voice.cleanup()


if __name__ == "__main__":
    import os

    if not os.environ.get("GROQ_API_KEY"):
        print("\033[91mError: GROQ_API_KEY not set\033[0m")
        exit(1)

    ticket = {
        "id": "PROJ-123",
        "title": "Add user notification preferences page",
        "description": "Create a new settings page where users can manage their notification preferences.",
        "acceptance_criteria": "User can toggle email, push, and in-app notifications.",
    }

    session = RefinementSession(use_voice=False)
    try:
        result = session.run_session(ticket)
        print(f"\nFinal estimate: {result['estimate']} points")
    finally:
        session.cleanup()
