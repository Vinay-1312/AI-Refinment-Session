#!/usr/bin/env python3
"""
Multi-Agent Story Point Refinement System

A CLI tool that simulates a sprint refinement meeting with 5 AI agents
discussing and estimating tickets like a real development team.
"""

import argparse
import json
import os
import sys
from typing import Optional

from config import AGENTS, BOLD, RESET_COLOR


def check_dependencies(need_jira: bool = False) -> bool:
    """Check if required dependencies are installed."""
    missing = []

    try:
        import groq
    except ImportError:
        missing.append("groq")

    try:
        import edge_tts
    except ImportError:
        missing.append("edge-tts")

    if need_jira:
        try:
            import jira
        except ImportError:
            missing.append("jira")

    if missing:
        print(f"\033[91mMissing dependencies: {', '.join(missing)}\033[0m")
        print(f"Install with: pip install {' '.join(missing)}")
        return False

    return True


def check_api_key() -> bool:
    """Check if the Groq API key is set."""
    if not os.environ.get("GROQ_API_KEY"):
        print("\033[91mError: GROQ_API_KEY environment variable not set\033[0m")
        print("\nTo set it:")
        print("  Windows (CMD):    set GROQ_API_KEY=your_key_here")
        print("  Windows (PS):     $env:GROQ_API_KEY='your_key_here'")
        print("  Linux/Mac:        export GROQ_API_KEY=your_key_here")
        print("\nGet your free API key at: https://console.groq.com/keys")
        return False
    return True


def check_jira_credentials() -> bool:
    """Check if Jira credentials are configured."""
    required = ["JIRA_SERVER", "JIRA_EMAIL", "JIRA_API_TOKEN"]
    missing = [var for var in required if not os.environ.get(var)]

    if missing:
        print(f"\033[91mError: Missing Jira environment variables: {', '.join(missing)}\033[0m")
        print("\nTo configure Jira integration:")
        print("  1. Go to https://id.atlassian.com/manage-profile/security/api-tokens")
        print("  2. Create an API token")
        print("  3. Set environment variables:")
        print("     Windows (CMD):")
        print("       set JIRA_SERVER=https://yoursite.atlassian.net")
        print("       set JIRA_EMAIL=your.email@example.com")
        print("       set JIRA_API_TOKEN=your_api_token")
        print("     Windows (PS):")
        print("       $env:JIRA_SERVER='https://yoursite.atlassian.net'")
        print("       $env:JIRA_EMAIL='your.email@example.com'")
        print("       $env:JIRA_API_TOKEN='your_api_token'")
        print("     Linux/Mac:")
        print("       export JIRA_SERVER=https://yoursite.atlassian.net")
        print("       export JIRA_EMAIL=your.email@example.com")
        print("       export JIRA_API_TOKEN=your_api_token")
        return False
    return True


def load_ticket_from_jira(issue_key: str):
    """
    Load ticket information from a Jira issue.

    Args:
        issue_key: Jira issue key (e.g., "PROJ-123")

    Returns:
        Tuple of (ticket_dict, jira_client)
    """
    from jira_client import JiraClient, JiraError

    client = JiraClient(
        server=os.environ["JIRA_SERVER"],
        email=os.environ["JIRA_EMAIL"],
        api_token=os.environ["JIRA_API_TOKEN"],
    )

    try:
        ticket = client.get_issue(issue_key)
        return ticket, client
    except JiraError as e:
        print(f"\033[91mError fetching Jira issue: {e.user_message()}\033[0m")
        sys.exit(1)


def interactive_ticket_input() -> dict:
    """Interactively collect ticket information from user."""
    print(f"\n{BOLD}Enter Ticket Details{RESET_COLOR}")
    print("-" * 40)

    ticket_id = input("Ticket ID (e.g., PROJ-123): ").strip() or "TICKET-001"
    title = input("Title: ").strip()

    if not title:
        print("\033[91mError: Title is required\033[0m")
        sys.exit(1)

    print("Description (press Enter twice to finish):")
    description_lines = []
    while True:
        line = input()
        if line == "":
            if description_lines:
                break
            continue
        description_lines.append(line)
    description = "\n".join(description_lines)

    print("Acceptance Criteria (press Enter twice to finish):")
    ac_lines = []
    while True:
        line = input()
        if line == "":
            if ac_lines:
                break
            continue
        ac_lines.append(line)
    acceptance_criteria = "\n".join(ac_lines)

    return {
        "id": ticket_id,
        "title": title,
        "description": description,
        "acceptance_criteria": acceptance_criteria,
    }


def load_ticket_from_file(filepath: str) -> dict:
    """Load ticket information from a JSON file."""
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            ticket = json.load(f)

        # Validate required fields
        required = ["title"]
        for field in required:
            if field not in ticket:
                print(f"\033[91mError: Missing required field '{field}' in ticket file\033[0m")
                sys.exit(1)

        # Set defaults
        ticket.setdefault("id", "TICKET-001")
        ticket.setdefault("description", "")
        ticket.setdefault("acceptance_criteria", "")

        return ticket
    except json.JSONDecodeError as e:
        print(f"\033[91mError: Invalid JSON in ticket file: {e}\033[0m")
        sys.exit(1)
    except FileNotFoundError:
        print(f"\033[91mError: Ticket file not found: {filepath}\033[0m")
        sys.exit(1)


def print_banner():
    """Print the application banner."""
    banner = """
    ╔═══════════════════════════════════════════════════════════════╗
    ║         Multi-Agent Story Point Refinement System             ║
    ║                                                               ║
    ║  5 AI agents discuss and estimate your tickets like a real    ║
    ║  sprint refinement meeting.                                   ║
    ╚═══════════════════════════════════════════════════════════════╝
    """
    print(f"\033[96m{banner}\033[0m")


def print_team():
    """Print information about the agent team."""
    print(f"\n{BOLD}Your Refinement Team:{RESET_COLOR}")
    print("-" * 40)
    for role, config in AGENTS.items():
        from config import AGENT_COLORS
        color = AGENT_COLORS.get(role, "")
        print(f"  {color}• {config['name']}{RESET_COLOR}")
        print(f"    Expertise: {config['expertise']}")
    print()


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Multi-Agent Story Point Refinement System",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s                           Interactive mode
  %(prog)s --file ticket.json        Load ticket from JSON file
  %(prog)s --no-voice                Text-only mode (no audio)
  %(prog)s --quiet                   Minimal output

Jira Integration:
  %(prog)s --jira PROJ-123                          Load from Jira
  %(prog)s --jira PROJ-123 --jira-comment           Post summary to Jira
  %(prog)s --jira PROJ-123 --jira-update-points     Update story points
  %(prog)s --jira PROJ-123 --jira-comment --jira-update-points  Full integration

Ticket JSON format:
  {
    "id": "PROJ-123",
    "title": "Add OAuth2 authentication",
    "description": "Implement OAuth2 with Google and GitHub",
    "acceptance_criteria": "Users can sign in, link accounts"
  }

Jira environment variables:
  JIRA_SERVER      https://yoursite.atlassian.net
  JIRA_EMAIL       your.email@example.com
  JIRA_API_TOKEN   your_api_token (from Atlassian account settings)
        """,
    )

    parser.add_argument(
        "--file", "-f",
        type=str,
        help="Load ticket from a JSON file",
    )
    parser.add_argument(
        "--no-voice",
        action="store_true",
        help="Disable voice output (text-only mode)",
    )
    parser.add_argument(
        "--quiet", "-q",
        action="store_true",
        help="Minimal output (just the final estimate)",
    )
    parser.add_argument(
        "--save", "-s",
        type=str,
        metavar="FILE",
        help="Save transcript to specified file",
    )
    parser.add_argument(
        "--team",
        action="store_true",
        help="Show information about the agent team and exit",
    )

    # Jira integration arguments
    parser.add_argument(
        "--jira", "-j",
        type=str,
        metavar="ISSUE_KEY",
        help="Load ticket from Jira issue (e.g., PROJ-123)",
    )
    parser.add_argument(
        "--jira-comment",
        action="store_true",
        help="Post refinement summary as a comment on the Jira issue",
    )
    parser.add_argument(
        "--jira-update-points",
        action="store_true",
        help="Update story points field on Jira issue after consensus",
    )
    parser.add_argument(
        "--jira-full-transcript",
        action="store_true",
        help="Include full discussion in Jira comment (default: summary only)",
    )

    args = parser.parse_args()

    # Show team info and exit
    if args.team:
        print_banner()
        print_team()
        return

    # Print banner unless quiet mode
    if not args.quiet:
        print_banner()

    # Check dependencies and API key
    if not check_dependencies(need_jira=bool(args.jira)):
        sys.exit(1)

    if not check_api_key():
        sys.exit(1)

    # Import session here (after dependency check)
    from session import RefinementSession

    # Get ticket information
    jira_client = None

    if args.jira:
        # Load from Jira
        if not check_jira_credentials():
            sys.exit(1)
        ticket, jira_client = load_ticket_from_jira(args.jira)
        if not args.quiet:
            print(f"Loaded issue from Jira: {args.jira}")
            print(f"URL: {ticket.get('jira_url', 'N/A')}")
    elif args.file:
        ticket = load_ticket_from_file(args.file)
        if not args.quiet:
            print(f"Loaded ticket from: {args.file}")
    else:
        if not args.quiet:
            print_team()
        ticket = interactive_ticket_input()

    # Display ticket summary
    if not args.quiet:
        print(f"\n{BOLD}Ticket Summary:{RESET_COLOR}")
        print("-" * 40)
        print(f"ID: {ticket['id']}")
        print(f"Title: {ticket['title']}")
        print(f"Description: {ticket['description'][:100]}..." if len(ticket.get('description', '')) > 100 else f"Description: {ticket.get('description', 'N/A')}")
        print()

        # Confirm before starting
        confirm = input("Start refinement session? [Y/n]: ").strip().lower()
        if confirm == 'n':
            print("Session cancelled.")
            return

    # Run the session
    use_voice = not args.no_voice
    verbose = not args.quiet

    session = RefinementSession(use_voice=use_voice, verbose=verbose)

    try:
        result = session.run_session(ticket)

        # Always print the final estimate
        print(f"\n{'='*60}")
        print(f"{BOLD}FINAL ESTIMATE: {result['estimate']} story points{RESET_COLOR}")
        print(f"Consensus: {result['consensus_type']}")
        print(f"{'='*60}\n")

        # Print vote breakdown
        if not args.quiet:
            print("Vote breakdown:")
            for role, points in result['final_votes'].items():
                agent = session.team.get_agent(role)
                print(f"  {agent.name}: {points} points")
            print()

        # Handle Jira updates if connected
        if jira_client and args.jira:
            from jira_client import JiraError, format_transcript_as_jira_comment

            # Post comment if requested
            if args.jira_comment:
                try:
                    comment = format_transcript_as_jira_comment(
                        result['transcript'],
                        result['estimate'],
                        result['consensus_type'],
                        final_votes=result.get('final_votes'),
                        duration_seconds=result.get('session_metadata', {}).get('duration_seconds'),
                        include_full_discussion=args.jira_full_transcript,
                    )
                    jira_client.add_comment(args.jira, comment)
                    print(f"\033[92mPosted refinement summary to {args.jira}\033[0m")
                except JiraError as e:
                    print(f"\033[91mFailed to post comment: {e.user_message()}\033[0m")

            # Update story points if requested
            if args.jira_update_points:
                try:
                    jira_client.update_story_points(args.jira, result['estimate'])
                    print(f"\033[92mUpdated story points on {args.jira} to {result['estimate']}\033[0m")
                except JiraError as e:
                    print(f"\033[91mFailed to update story points: {e.user_message()}\033[0m")

        # Save transcript if requested
        if args.save:
            session.save_transcript(result, args.save)
        elif not args.quiet:
            save = input("Save transcript? [y/N]: ").strip().lower()
            if save == 'y':
                filename = session.save_transcript(result)
                print(f"Saved to: {filename}")

    except KeyboardInterrupt:
        print("\n\nSession interrupted by user.")
        sys.exit(130)
    except Exception as e:
        print(f"\n\033[91mError during session: {e}\033[0m")
        if not args.quiet:
            import traceback
            traceback.print_exc()
        sys.exit(1)
    finally:
        session.cleanup()


if __name__ == "__main__":
    main()
