"""
Agent implementation with Groq LLM integration.
Each agent represents a team member in the refinement session.
"""

import os
import time
import re
from typing import Optional
from concurrent.futures import ThreadPoolExecutor, as_completed

try:
    from groq import Groq
except ImportError:
    Groq = None

from config import (
    AGENTS,
    SYSTEM_PROMPTS,
    GROQ_MODEL,
    GROQ_FALLBACK_MODEL,
    MAX_TOKENS,
    TEMPERATURE,
    RATE_LIMIT_DELAY,
    FIBONACCI_SCALE,
    AGENT_COLORS,
    RESET_COLOR,
    BOLD,
)


class Agent:
    """Represents an agent in the refinement session."""

    def __init__(self, role: str, groq_client: Optional["Groq"] = None):
        """
        Initialize an agent.

        Args:
            role: The agent's role (e.g., 'tech_lead', 'scrum_master')
            groq_client: Optional shared Groq client instance
        """
        if role not in AGENTS:
            raise ValueError(f"Unknown role: {role}")

        self.role = role
        self.config = AGENTS[role]
        self.name = self.config["name"]
        self.speaking_order = self.config["speaking_order"]
        self.system_prompt = SYSTEM_PROMPTS[role]
        self.color = AGENT_COLORS.get(role, "")

        # Initialize Groq client
        if groq_client:
            self.client = groq_client
        elif Groq:
            api_key = os.environ.get("GROQ_API_KEY")
            if not api_key:
                raise ValueError("GROQ_API_KEY environment variable not set")
            self.client = Groq(api_key=api_key)
        else:
            raise ImportError("groq package not installed. Run: pip install groq")

        self.conversation_history = []

    def _call_llm(self, user_prompt: str, retries: int = 2) -> str:
        """
        Make an LLM call to Groq.

        Args:
            user_prompt: The prompt to send
            retries: Number of retries on failure

        Returns:
            The LLM response text
        """
        messages = [
            {"role": "system", "content": self.system_prompt},
            *self.conversation_history,
            {"role": "user", "content": user_prompt},
        ]

        for attempt in range(retries + 1):
            try:
                model = GROQ_MODEL if attempt == 0 else GROQ_FALLBACK_MODEL
                response = self.client.chat.completions.create(
                    model=model,
                    messages=messages,
                    max_tokens=MAX_TOKENS,
                    temperature=TEMPERATURE,
                )
                return response.choices[0].message.content.strip()

            except Exception as e:
                error_str = str(e).lower()
                if "rate_limit" in error_str or "429" in str(e):
                    # Rate limited - wait and retry
                    wait_time = RATE_LIMIT_DELAY * (attempt + 1) * 2
                    print(f"\033[93mRate limited, waiting {wait_time}s...\033[0m")
                    time.sleep(wait_time)
                elif attempt < retries:
                    print(f"\033[93mRetrying ({attempt + 1}/{retries})...\033[0m")
                    time.sleep(RATE_LIMIT_DELAY)
                else:
                    return f"[Error: Unable to generate response - {e}]"

        return "[Error: Max retries exceeded]"

    def respond(self, prompt: str, add_to_history: bool = True) -> str:
        """
        Generate a response to a prompt.

        Args:
            prompt: The prompt to respond to
            add_to_history: Whether to add this exchange to conversation history

        Returns:
            The agent's response
        """
        response = self._call_llm(prompt)

        if add_to_history:
            self.conversation_history.append({"role": "user", "content": prompt})
            self.conversation_history.append({"role": "assistant", "content": response})

        return response

    def vote(self, prompt: str) -> tuple[int, str]:
        """
        Cast a vote for story points.

        Args:
            prompt: The voting prompt with context

        Returns:
            Tuple of (story_points, justification)
        """
        response = self.respond(prompt, add_to_history=False)

        # Extract the number from the response
        points = self._extract_points(response)

        return points, response

    def _extract_points(self, response: str) -> int:
        """Extract story points from a response."""
        text = response.lower()

        # Look for patterns - ordered by specificity
        patterns = [
            # "I'm going with 8" / "going with 8"
            r"going\s+with\s+(\d+)",
            # "I vote 8" / "my vote is 8"
            r"(?:my\s+)?vote\s+(?:is\s+)?(\d+)",
            # "I'll say 8" / "I say 8"
            r"(?:i'll|i)\s+say\s+(\d+)",
            # "I'm thinking 8" / "thinking 8"
            r"thinking\s+(\d+)",
            # "I estimate 8"
            r"estimate\s+(\d+)",
            # "8 points" / "8 story points"
            r"(\d+)\s*(?:story\s*)?points?",
            # "stick with 8" / "sticking with 8"
            r"stick(?:ing)?\s+with\s+(\d+)",
            # "changing to 8"
            r"chang(?:e|ing)\s+to\s+(\d+)",
            # Just a number at word boundary
            r"\b(\d+)\b",
        ]

        for pattern in patterns:
            match = re.search(pattern, text)
            if match:
                points = int(match.group(1))
                # Only accept valid Fibonacci numbers
                if points in FIBONACCI_SCALE:
                    return points
                # If close to a Fibonacci, snap to it
                if points <= 21:
                    closest = min(FIBONACCI_SCALE, key=lambda x: abs(x - points))
                    return closest

        # Default to middle value if parsing fails
        return 5

    def format_response(self, response: str) -> str:
        """Format a response with agent name and color."""
        return f"{self.color}{BOLD}{self.name}:{RESET_COLOR} {self.color}{response}{RESET_COLOR}"

    def clear_history(self) -> None:
        """Clear the conversation history."""
        self.conversation_history = []


class AgentTeam:
    """Manages a team of agents for the refinement session."""

    def __init__(self):
        """Initialize the agent team."""
        api_key = os.environ.get("GROQ_API_KEY")
        if not api_key:
            raise ValueError("GROQ_API_KEY environment variable not set")

        if not Groq:
            raise ImportError("groq package not installed. Run: pip install groq")

        # Shared client for all agents
        self.client = Groq(api_key=api_key)

        # Create all agents
        self.agents = {
            role: Agent(role, self.client)
            for role in AGENTS.keys()
        }

        # Sort by speaking order
        self._speaking_order = sorted(
            self.agents.keys(),
            key=lambda r: self.agents[r].speaking_order
        )

    def get_agent(self, role: str) -> Agent:
        """Get an agent by role."""
        return self.agents.get(role)

    def get_speaking_order(self) -> list[str]:
        """Get the roles in speaking order."""
        return self._speaking_order.copy()

    def parallel_respond(self, prompts: dict[str, str], delay: float = RATE_LIMIT_DELAY) -> dict[str, str]:
        """
        Get responses from multiple agents in parallel (with rate limiting).

        Args:
            prompts: Dict mapping role to prompt
            delay: Delay between API calls to respect rate limits

        Returns:
            Dict mapping role to response
        """
        responses = {}

        # Use ThreadPoolExecutor for parallel execution
        # But stagger the calls to avoid rate limits
        with ThreadPoolExecutor(max_workers=len(prompts)) as executor:
            futures = {}

            for i, (role, prompt) in enumerate(prompts.items()):
                # Stagger submissions to avoid rate limit
                if i > 0:
                    time.sleep(delay)

                agent = self.agents[role]
                future = executor.submit(agent.respond, prompt)
                futures[future] = role

            for future in as_completed(futures):
                role = futures[future]
                try:
                    responses[role] = future.result()
                except Exception as e:
                    responses[role] = f"[Error: {e}]"

        return responses

    def parallel_vote(self, prompts: dict[str, str], delay: float = RATE_LIMIT_DELAY) -> dict[str, tuple[int, str]]:
        """
        Get votes from multiple agents in parallel (with rate limiting).

        Args:
            prompts: Dict mapping role to voting prompt
            delay: Delay between API calls

        Returns:
            Dict mapping role to (points, justification) tuple
        """
        votes = {}

        with ThreadPoolExecutor(max_workers=len(prompts)) as executor:
            futures = {}

            for i, (role, prompt) in enumerate(prompts.items()):
                if i > 0:
                    time.sleep(delay)

                agent = self.agents[role]
                future = executor.submit(agent.vote, prompt)
                futures[future] = role

            for future in as_completed(futures):
                role = futures[future]
                try:
                    votes[role] = future.result()
                except Exception as e:
                    votes[role] = (5, f"[Error: {e}]")

        return votes

    def clear_all_history(self) -> None:
        """Clear conversation history for all agents."""
        for agent in self.agents.values():
            agent.clear_history()


if __name__ == "__main__":
    # Test the agent system
    print("Testing Agent System...")

    # Check for API key
    if not os.environ.get("GROQ_API_KEY"):
        print("\033[91mError: GROQ_API_KEY not set\033[0m")
        print("Set it with: export GROQ_API_KEY=your_key_here")
        exit(1)

    team = AgentTeam()

    # Test single response
    tech_lead = team.get_agent("tech_lead")
    response = tech_lead.respond("What factors do you consider when estimating technical complexity?")
    print(tech_lead.format_response(response))
    print()

    # Test parallel responses
    print("Testing parallel responses...")
    prompts = {
        "tech_lead": "Briefly describe your role in refinement.",
        "qa_engineer": "Briefly describe your role in refinement.",
    }
    responses = team.parallel_respond(prompts)
    for role, resp in responses.items():
        agent = team.get_agent(role)
        print(agent.format_response(resp))
        print()
