"""
Edge TTS voice handler for text-to-speech synthesis.
Provides async TTS generation and audio playback.
"""

import asyncio
import tempfile
import os
import sys
from pathlib import Path
from threading import Lock

try:
    import edge_tts
except ImportError:
    edge_tts = None

from config import AGENT_VOICES, FALLBACK_VOICE


class VoiceHandler:
    """Handles text-to-speech conversion using Edge TTS."""

    def __init__(self, enabled: bool = True):
        """
        Initialize the voice handler.

        Args:
            enabled: Whether voice output is enabled
        """
        self.enabled = enabled and edge_tts is not None
        self.temp_dir = tempfile.mkdtemp(prefix="refinement_audio_")
        self._audio_counter = 0
        self._lock = Lock()
        self._loop = None
        self._pygame_initialized = False

        if enabled and edge_tts is None:
            print("\033[93mWarning: edge-tts not installed. Running in text-only mode.\033[0m")
            print("Install with: pip install edge-tts\n")

        # Initialize pygame once if available
        if self.enabled:
            try:
                import pygame
                pygame.mixer.init(frequency=22050, size=-16, channels=2, buffer=512)
                self._pygame_initialized = True
            except Exception:
                pass

    def _get_voice_for_agent(self, agent_role: str) -> str:
        """Get the Edge TTS voice for a specific agent."""
        voice = AGENT_VOICES.get(agent_role)
        if voice is None:
            print(f"\033[93mWarning: No voice mapping for '{agent_role}', using default\033[0m")
            voice = "en-US-AriaNeural"
        return voice

    def _get_event_loop(self):
        """Get or create an event loop that works on Windows."""
        try:
            loop = asyncio.get_event_loop()
            if loop.is_closed():
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
            return loop
        except RuntimeError:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            return loop

    async def _synthesize_speech(self, text: str, voice: str, output_file: str, use_fallback: bool = True) -> bool:
        """
        Synthesize speech from text using Edge TTS.

        Args:
            text: Text to convert to speech
            voice: Edge TTS voice name
            output_file: Path to save the audio file
            use_fallback: Whether to try fallback voice on failure

        Returns:
            True if successful, False otherwise
        """
        try:
            communicate = edge_tts.Communicate(text, voice)
            await communicate.save(output_file)
            # Check if file was actually created with content
            if os.path.exists(output_file) and os.path.getsize(output_file) > 0:
                return True
            raise Exception("No audio generated")
        except Exception as e:
            print(f"\033[93mTTS failed for voice {voice}: {e}\033[0m")
            # Try fallback voice
            if use_fallback and voice != FALLBACK_VOICE:
                print(f"\033[93mRetrying with fallback voice {FALLBACK_VOICE}...\033[0m")
                try:
                    communicate = edge_tts.Communicate(text, FALLBACK_VOICE)
                    await communicate.save(output_file)
                    if os.path.exists(output_file) and os.path.getsize(output_file) > 0:
                        return True
                except Exception as e2:
                    print(f"\033[91mFallback TTS also failed: {e2}\033[0m")
            return False

    def _play_audio(self, audio_file: str) -> None:
        """
        Play an audio file using the system's default player.

        Args:
            audio_file: Path to the audio file
        """
        try:
            if sys.platform == "win32":
                # Try pygame first (already initialized)
                if self._pygame_initialized:
                    try:
                        import pygame
                        pygame.mixer.music.load(audio_file)
                        pygame.mixer.music.play()
                        while pygame.mixer.music.get_busy():
                            pygame.time.Clock().tick(10)
                        return
                    except Exception as e:
                        print(f"\033[93mPygame playback failed: {e}\033[0m")

                # Fallback: use PowerShell with Windows Media Player COM object
                try:
                    import subprocess
                    # Use PowerShell to play audio synchronously
                    ps_command = f'''
                    Add-Type -AssemblyName presentationCore
                    $player = New-Object System.Windows.Media.MediaPlayer
                    $player.Open('{audio_file}')
                    $player.Play()
                    Start-Sleep -Milliseconds 500
                    while ($player.Position -lt $player.NaturalDuration.TimeSpan) {{
                        Start-Sleep -Milliseconds 100
                    }}
                    $player.Close()
                    '''
                    subprocess.run(
                        ["powershell", "-Command", ps_command],
                        capture_output=True,
                        creationflags=subprocess.CREATE_NO_WINDOW
                    )
                    return
                except Exception:
                    pass

                # Last resort: start command
                os.system(f'start /wait "" "{audio_file}"')

            elif sys.platform == "darwin":
                os.system(f'afplay "{audio_file}"')
            else:
                result = os.system(f'mpv --no-video "{audio_file}" 2>/dev/null')
                if result != 0:
                    result = os.system(f'aplay "{audio_file}" 2>/dev/null')
                    if result != 0:
                        os.system(f'paplay "{audio_file}" 2>/dev/null')
        except Exception as e:
            print(f"\033[91mAudio playback error: {e}\033[0m")

    def speak(self, text: str, agent_role: str) -> None:
        """
        Convert text to speech and play it.

        Args:
            text: Text to speak
            agent_role: Role of the agent (for voice selection)
        """
        if not self.enabled:
            return

        with self._lock:
            voice = self._get_voice_for_agent(agent_role)
            self._audio_counter += 1
            audio_file = os.path.join(self.temp_dir, f"speech_{self._audio_counter}.mp3")

            try:
                # Use a fresh event loop for each synthesis to avoid Windows issues
                loop = self._get_event_loop()
                loop.run_until_complete(self._synthesize_speech(text, voice, audio_file))

                if os.path.exists(audio_file) and os.path.getsize(audio_file) > 0:
                    self._play_audio(audio_file)
                else:
                    print(f"\033[91mFailed to generate audio for {agent_role}\033[0m")
            except Exception as e:
                print(f"\033[91mSpeech error for {agent_role}: {e}\033[0m")

    async def speak_async(self, text: str, agent_role: str) -> str:
        """
        Async version: synthesize speech and return the audio file path.

        Args:
            text: Text to speak
            agent_role: Role of the agent (for voice selection)

        Returns:
            Path to the generated audio file, or empty string on failure
        """
        if not self.enabled:
            return ""

        voice = self._get_voice_for_agent(agent_role)
        self._audio_counter += 1
        audio_file = os.path.join(self.temp_dir, f"speech_{self._audio_counter}.mp3")

        success = await self._synthesize_speech(text, voice, audio_file)
        return audio_file if success else ""

    def play_file(self, audio_file: str) -> None:
        """Play a pre-generated audio file."""
        if self.enabled and os.path.exists(audio_file):
            self._play_audio(audio_file)

    def cleanup(self) -> None:
        """Clean up temporary audio files."""
        try:
            if self._pygame_initialized:
                import pygame
                pygame.mixer.quit()
        except Exception:
            pass

        try:
            import shutil
            if os.path.exists(self.temp_dir):
                shutil.rmtree(self.temp_dir)
        except Exception:
            pass

    def __del__(self):
        """Destructor to clean up temp files."""
        self.cleanup()


async def list_voices() -> list:
    """List all available Edge TTS voices."""
    if edge_tts is None:
        return []

    voices = await edge_tts.list_voices()
    return [v["ShortName"] for v in voices if v["Locale"].startswith("en-")]


if __name__ == "__main__":
    # Test the voice handler
    print("Testing Voice Handler...")

    handler = VoiceHandler(enabled=True)

    test_texts = {
        "scrum_master": "Hello team, let's start our refinement session.",
        "tech_lead": "I see some architectural complexity here.",
        "senior_dev": "The implementation shouldn't be too difficult.",
        "qa_engineer": "We'll need comprehensive test coverage.",
        "product_owner": "Let me clarify the requirements.",
    }

    for role, text in test_texts.items():
        print(f"\nTesting {role}...")
        handler.speak(text, role)

    handler.cleanup()
    print("\nTest complete!")
