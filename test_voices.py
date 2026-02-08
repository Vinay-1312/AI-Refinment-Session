#!/usr/bin/env python3
"""Quick test script to verify Edge TTS voices are working."""

import asyncio
import sys

try:
    import edge_tts
except ImportError:
    print("edge-tts not installed. Run: pip install edge-tts")
    sys.exit(1)


async def list_us_voices():
    """List all available US English voices."""
    voices = await edge_tts.list_voices()
    us_voices = [v for v in voices if v["Locale"] == "en-US"]

    print("Available en-US voices:")
    print("-" * 50)
    for v in sorted(us_voices, key=lambda x: x["ShortName"]):
        print(f"  {v['ShortName']:30} ({v['Gender']})")
    return [v["ShortName"] for v in us_voices]


async def test_voice(voice_name: str, text: str = "Hello, this is a test."):
    """Test a specific voice."""
    import tempfile
    import os

    print(f"\nTesting voice: {voice_name}")
    try:
        with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as f:
            temp_file = f.name

        communicate = edge_tts.Communicate(text, voice_name)
        await communicate.save(temp_file)

        if os.path.exists(temp_file) and os.path.getsize(temp_file) > 0:
            print(f"  ✓ {voice_name} works! (file size: {os.path.getsize(temp_file)} bytes)")
            os.unlink(temp_file)
            return True
        else:
            print(f"  ✗ {voice_name} failed - no audio generated")
            return False
    except Exception as e:
        print(f"  ✗ {voice_name} failed: {e}")
        return False


async def main():
    # List available voices
    available = await list_us_voices()

    # Test the voices we want to use
    print("\n" + "=" * 50)
    print("Testing configured voices:")
    print("=" * 50)

    test_voices = {
        "scrum_master": "en-US-SteffanNeural",
        "tech_lead": "en-US-GuyNeural",
        "senior_dev": "en-US-ChristopherNeural",
        "qa_engineer": "en-US-JennyNeural",
        "product_owner": "en-US-AriaNeural",
    }

    results = {}
    for role, voice in test_voices.items():
        results[role] = await test_voice(voice, f"Hello, I am the {role.replace('_', ' ')}.")

    print("\n" + "=" * 50)
    print("Summary:")
    print("=" * 50)
    all_ok = True
    for role, ok in results.items():
        status = "✓ OK" if ok else "✗ FAILED"
        print(f"  {role:20} {status}")
        if not ok:
            all_ok = False

    if not all_ok:
        print("\nSome voices failed. Try alternative voices from the list above.")
        print("Edit config.py AGENT_VOICES to change voice assignments.")


if __name__ == "__main__":
    asyncio.run(main())
