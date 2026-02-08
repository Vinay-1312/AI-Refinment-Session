"""
Jira API client for the Multi-Agent Story Point Refinement System.
Handles fetching issues, posting comments, and updating story points.
"""

import os
import re
import time
from typing import Optional

try:
    from jira import JIRA
    from jira.exceptions import JIRAError
except ImportError:
    JIRA = None
    JIRAError = Exception


# Custom exceptions
class JiraError(Exception):
    """Base exception for Jira-related errors."""

    def __init__(
        self,
        message: str,
        status_code: int = None,
        issue_key: str = None,
        recoverable: bool = False,
    ):
        self.message = message
        self.status_code = status_code
        self.issue_key = issue_key
        self.recoverable = recoverable
        super().__init__(self.message)

    def user_message(self) -> str:
        """Get user-friendly error message with suggestions."""
        suggestions = {
            401: "Check your JIRA_EMAIL and JIRA_API_TOKEN are correct.",
            403: "Your Jira account may not have permission for this operation.",
            404: f"Issue '{self.issue_key}' was not found. Check the issue key.",
            429: "Rate limited. Please wait a moment and try again.",
        }

        base_msg = f"Jira Error: {self.message}"
        if self.status_code in suggestions:
            base_msg += f"\nSuggestion: {suggestions[self.status_code]}"
        return base_msg


class JiraAuthError(JiraError):
    """Authentication or permission error."""

    pass


class JiraNotFoundError(JiraError):
    """Issue or field not found."""

    pass


class JiraFieldError(JiraError):
    """Error related to field operations."""

    pass


class JiraClient:
    """Client for interacting with Jira Cloud API."""

    # Common story points field names to search for
    STORY_POINTS_FIELD_NAMES = [
        "Story Points",
        "Story point estimate",
        "Story Point Estimate",
        "Estimation",
        "Points",
    ]

    # Common acceptance criteria field names
    ACCEPTANCE_CRITERIA_FIELD_NAMES = [
        "Acceptance Criteria",
        "AC",
        "Acceptance criteria",
        "Definition of Done",
    ]

    def __init__(
        self,
        server: str,
        email: str,
        api_token: str,
        story_points_field: str = None,
    ):
        """
        Initialize Jira client with authentication credentials.

        Args:
            server: Jira server URL (e.g., "https://yoursite.atlassian.net")
            email: User email for authentication
            api_token: API token from Jira account settings
            story_points_field: Optional custom field ID for story points (auto-discovered if not provided)
        """
        if JIRA is None:
            raise ImportError(
                "jira package not installed. Run: pip install jira"
            )

        self.server = server.rstrip("/")
        self.email = email
        self._story_points_field = story_points_field
        self._story_points_field_discovered = False

        try:
            self.client = JIRA(
                server=self.server,
                basic_auth=(email, api_token),
            )
        except Exception as e:
            raise JiraAuthError(
                f"Failed to connect to Jira: {e}",
                status_code=401,
            )

    def test_connection(self) -> bool:
        """
        Test if the connection to Jira is valid.

        Returns:
            True if successful
        """
        try:
            self.client.myself()
            return True
        except Exception:
            return False

    def get_issue(self, issue_key: str) -> dict:
        """
        Fetch issue details from Jira.

        Args:
            issue_key: Jira issue key (e.g., "PROJ-123")

        Returns:
            dict with id, title, description, acceptance_criteria, jira_url, status, assignee

        Raises:
            JiraNotFoundError: If issue not found
            JiraAuthError: If permission denied
        """
        try:
            issue = self.client.issue(issue_key)
        except JIRAError as e:
            status_code = getattr(e, "status_code", None)
            if status_code == 404:
                raise JiraNotFoundError(
                    f"Issue {issue_key} not found",
                    status_code=404,
                    issue_key=issue_key,
                )
            elif status_code in (401, 403):
                raise JiraAuthError(
                    f"Permission denied for issue {issue_key}",
                    status_code=status_code,
                    issue_key=issue_key,
                )
            else:
                raise JiraError(
                    f"Failed to fetch issue: {e}",
                    status_code=status_code,
                    issue_key=issue_key,
                )

        # Extract fields
        fields = issue.fields

        # Get description (handle None and convert from Jira markup)
        description = fields.description or ""
        if description:
            description = self._convert_jira_markup(description)

        # Try to extract acceptance criteria
        acceptance_criteria = self._extract_acceptance_criteria(issue, description)

        # Get assignee name if exists
        assignee = ""
        if fields.assignee:
            assignee = fields.assignee.displayName

        return {
            "id": issue.key,
            "title": fields.summary or "",
            "description": description,
            "acceptance_criteria": acceptance_criteria,
            "jira_url": f"{self.server}/browse/{issue.key}",
            "status": str(fields.status) if fields.status else "",
            "assignee": assignee,
        }

    def add_comment(self, issue_key: str, comment_body: str) -> str:
        """
        Add a comment to a Jira issue.

        Args:
            issue_key: Jira issue key
            comment_body: Comment text (supports Jira wiki markup)

        Returns:
            Comment ID on success

        Raises:
            JiraError: If unable to add comment
        """
        try:
            comment = self.client.add_comment(issue_key, comment_body)
            return comment.id
        except JIRAError as e:
            status_code = getattr(e, "status_code", None)
            if status_code in (401, 403):
                raise JiraAuthError(
                    f"Permission denied to comment on {issue_key}",
                    status_code=status_code,
                    issue_key=issue_key,
                )
            raise JiraError(
                f"Failed to add comment: {e}",
                status_code=status_code,
                issue_key=issue_key,
            )

    def update_story_points(self, issue_key: str, points: int) -> bool:
        """
        Update story points field on a Jira issue.

        Args:
            issue_key: Jira issue key
            points: Story points value

        Returns:
            True if successful

        Raises:
            JiraFieldError: If story points field not found
            JiraError: If unable to update
        """
        # Get the story points field ID
        field_id = self._get_story_points_field()

        if not field_id:
            raise JiraFieldError(
                "Story points field not found. Set JIRA_STORY_POINTS_FIELD env var with the custom field ID.",
                issue_key=issue_key,
            )

        try:
            issue = self.client.issue(issue_key)
            issue.update(fields={field_id: float(points)})
            return True
        except JIRAError as e:
            status_code = getattr(e, "status_code", None)
            if status_code in (401, 403):
                raise JiraAuthError(
                    f"Permission denied to update {issue_key}",
                    status_code=status_code,
                    issue_key=issue_key,
                )
            raise JiraError(
                f"Failed to update story points: {e}",
                status_code=status_code,
                issue_key=issue_key,
            )

    def find_story_points_field(self) -> Optional[str]:
        """
        Auto-discover the custom field ID for story points.

        Returns:
            Custom field ID (e.g., "customfield_10016") or None if not found
        """
        try:
            fields = self.client.fields()
            for field in fields:
                field_name = field.get("name", "")
                if field_name in self.STORY_POINTS_FIELD_NAMES:
                    return field.get("id")
            return None
        except Exception:
            return None

    def _get_story_points_field(self) -> Optional[str]:
        """Get story points field ID (cached after first discovery)."""
        if self._story_points_field:
            return self._story_points_field

        if not self._story_points_field_discovered:
            self._story_points_field = (
                os.environ.get("JIRA_STORY_POINTS_FIELD")
                or self.find_story_points_field()
            )
            self._story_points_field_discovered = True

        return self._story_points_field

    def _extract_acceptance_criteria(self, issue, description: str) -> str:
        """
        Extract acceptance criteria from issue fields or description.

        Args:
            issue: Jira issue object
            description: Already-extracted description text

        Returns:
            Acceptance criteria string
        """
        # First, try custom fields
        for field_name in self.ACCEPTANCE_CRITERIA_FIELD_NAMES:
            for field in self.client.fields():
                if field.get("name") == field_name:
                    field_id = field.get("id")
                    value = getattr(issue.fields, field_id, None)
                    if value:
                        return self._convert_jira_markup(str(value))

        # Try to parse from description
        patterns = [
            r"(?:Acceptance Criteria|AC)[:\s]*\n?(.*?)(?=\n\n|\Z)",
            r"(?:Given|When|Then).*?(?=\n\n|\Z)",
        ]

        for pattern in patterns:
            match = re.search(pattern, description, re.IGNORECASE | re.DOTALL)
            if match:
                return match.group(0).strip()

        return ""

    def _convert_jira_markup(self, text: str) -> str:
        """
        Convert Jira wiki markup to plain text.

        Args:
            text: Text with Jira markup

        Returns:
            Plain text
        """
        if not text:
            return ""

        # Handle Atlassian Document Format (ADF) JSON
        if isinstance(text, dict):
            return self._extract_text_from_adf(text)

        # Simple markup conversions
        conversions = [
            (r"\{color[^}]*\}(.*?)\{color\}", r"\1"),  # {color}text{color}
            (r"\{code[^}]*\}(.*?)\{code\}", r"\1"),  # {code}text{code}
            (r"\{noformat\}(.*?)\{noformat\}", r"\1"),  # {noformat}
            (r"\[([^\]|]+)\|([^\]]+)\]", r"\1"),  # [text|url] -> text
            (r"\[([^\]]+)\]", r"\1"),  # [text]
            (r"\*([^*]+)\*", r"\1"),  # *bold*
            (r"_([^_]+)_", r"\1"),  # _italic_
            (r"h[1-6]\.\s*", ""),  # h1. headers
            (r"^\*\s+", "- "),  # * bullets to - bullets
            (r"^#\s+", "- "),  # # numbered to bullets
        ]

        result = text
        for pattern, replacement in conversions:
            result = re.sub(pattern, replacement, result, flags=re.MULTILINE)

        return result.strip()

    def _extract_text_from_adf(self, adf: dict) -> str:
        """
        Extract plain text from Atlassian Document Format.

        Args:
            adf: ADF document dict

        Returns:
            Plain text
        """
        if not isinstance(adf, dict):
            return str(adf)

        text_parts = []

        def extract_recursive(node):
            if isinstance(node, dict):
                if node.get("type") == "text":
                    text_parts.append(node.get("text", ""))
                for child in node.get("content", []):
                    extract_recursive(child)
            elif isinstance(node, list):
                for item in node:
                    extract_recursive(item)

        extract_recursive(adf)
        return " ".join(text_parts).strip()


def format_transcript_as_jira_comment(
    transcript: list,
    estimate: int,
    consensus_type: str,
    final_votes: dict = None,
    duration_seconds: float = None,
    include_full_discussion: bool = False,
) -> str:
    """
    Format a refinement session transcript as a Jira comment.

    Args:
        transcript: List of transcript entries from session
        estimate: Final story point estimate
        consensus_type: How consensus was reached
        final_votes: Dict mapping role to points
        duration_seconds: Session duration
        include_full_discussion: If True, include all discussion; if False, summary only

    Returns:
        Formatted string using Jira wiki markup
    """
    lines = []

    # Header
    lines.append("h3. Story Point Refinement Session")
    lines.append("")

    # Final estimate with color
    lines.append(f"*Final Estimate:* {{color:green}}*{estimate} story points*{{color}}")
    lines.append(f"*Consensus Type:* {consensus_type}")

    # Duration
    if duration_seconds:
        minutes = int(duration_seconds // 60)
        seconds = int(duration_seconds % 60)
        lines.append(f"*Session Duration:* {minutes} minutes {seconds} seconds")

    lines.append("")

    # Vote breakdown table
    if final_votes:
        lines.append("h4. Vote Breakdown")
        lines.append("|| Team Member || Vote ||")
        for role, points in final_votes.items():
            # Convert role to display name
            role_names = {
                "tech_lead": "Marcus (Tech Lead)",
                "senior_dev": "Alex (Senior Developer)",
                "qa_engineer": "Jordan (QA Engineer)",
            }
            name = role_names.get(role, role)
            lines.append(f"| {name} | {points} |")
        lines.append("")

    # Discussion summary or full transcript
    if include_full_discussion:
        lines.append("h4. Full Discussion")
        for entry in transcript:
            if entry.get("role") != "system":
                agent = entry.get("agent_name", "Unknown")
                content = entry.get("content", "")[:500]  # Truncate long responses
                phase = entry.get("phase", "")
                lines.append(f"*{agent}* ({phase}):")
                lines.append(f"bq. {content}")
                lines.append("")
    else:
        # Just key discussion points
        lines.append("h4. Key Discussion Points")
        key_points = _extract_key_points(transcript)
        for point in key_points[:5]:  # Max 5 points
            lines.append(f"* {point}")
        lines.append("")

    # Footer
    lines.append("----")
    lines.append("_Generated by Multi-Agent Story Point Refinement System_")

    # Ensure we don't exceed Jira's comment limit (32KB)
    result = "\n".join(lines)
    if len(result) > 32000:
        result = result[:31900] + "\n\n_[Transcript truncated due to length]_"

    return result


def _extract_key_points(transcript: list) -> list:
    """
    Extract key discussion points from transcript.

    Args:
        transcript: List of transcript entries

    Returns:
        List of key point strings
    """
    key_points = []

    # Look for initial thoughts and concerns
    for entry in transcript:
        phase = entry.get("phase", "")
        content = entry.get("content", "")
        agent = entry.get("agent_name", "")

        # Skip system entries
        if entry.get("role") == "system":
            continue

        # Extract first sentence as a key point for initial review
        if phase == "initial_review" and agent != "Sarah (Scrum Master)":
            first_sentence = content.split(".")[0].strip()
            if first_sentence and len(first_sentence) > 20:
                key_points.append(f"{agent}: {first_sentence[:150]}")

        # Look for voting justifications
        if phase in ("voting", "revote") and "point" in content.lower():
            # Extract the justification
            match = re.search(r"because\s+(.+?)(?:\.|$)", content, re.IGNORECASE)
            if match:
                key_points.append(f"{agent}: {match.group(1)[:100]}")

    # Deduplicate and limit
    seen = set()
    unique_points = []
    for point in key_points:
        if point not in seen:
            seen.add(point)
            unique_points.append(point)

    return unique_points[:5]


def discover_fields():
    """Utility to discover available Jira fields including story points."""
    import os

    required_vars = ["JIRA_SERVER", "JIRA_EMAIL", "JIRA_API_TOKEN"]
    missing = [v for v in required_vars if not os.environ.get(v)]

    if missing:
        print(f"\033[91mMissing: {', '.join(missing)}\033[0m")
        return

    client = JiraClient(
        server=os.environ["JIRA_SERVER"],
        email=os.environ["JIRA_EMAIL"],
        api_token=os.environ["JIRA_API_TOKEN"],
    )

    print("\n\033[1mSearching for Story Points field...\033[0m\n")

    fields = client.client.fields()
    candidates = []

    for field in fields:
        name = field.get("name", "").lower()
        field_id = field.get("id", "")

        # Look for story points related fields
        if any(kw in name for kw in ["story", "point", "estimate", "sp"]):
            candidates.append((field.get("name"), field_id))

    if candidates:
        print("Possible story points fields found:")
        print("-" * 50)
        for name, fid in candidates:
            print(f"  {name}: \033[96m{fid}\033[0m")
        print("-" * 50)
        print(f"\nSet the correct one with:")
        print(f"  set JIRA_STORY_POINTS_FIELD=customfield_XXXXX")
    else:
        print("No obvious story points field found.")
        print("\nAll custom fields:")
        for field in fields:
            if field.get("id", "").startswith("customfield"):
                print(f"  {field.get('name')}: {field.get('id')}")


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "--discover-fields":
        discover_fields()
        exit(0)

    # Test the Jira client
    print("Testing Jira Client...")

    # Check for credentials
    required_vars = ["JIRA_SERVER", "JIRA_EMAIL", "JIRA_API_TOKEN"]
    missing = [v for v in required_vars if not os.environ.get(v)]

    if missing:
        print(f"\033[91mMissing environment variables: {', '.join(missing)}\033[0m")
        print("\nTo test, set:")
        print("  JIRA_SERVER=https://yoursite.atlassian.net")
        print("  JIRA_EMAIL=your@email.com")
        print("  JIRA_API_TOKEN=your_token")
        exit(1)

    client = JiraClient(
        server=os.environ["JIRA_SERVER"],
        email=os.environ["JIRA_EMAIL"],
        api_token=os.environ["JIRA_API_TOKEN"],
    )

    if client.test_connection():
        print("\033[92mConnection successful!\033[0m")

        # Try to find story points field
        field = client.find_story_points_field()
        if field:
            print(f"Story points field: {field}")
        else:
            print("Story points field not found (may need to set JIRA_STORY_POINTS_FIELD)")
    else:
        print("\033[91mConnection failed!\033[0m")
