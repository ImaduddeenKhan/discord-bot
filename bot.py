import discord
from discord.ext import commands
import asyncio
import os
from datetime import datetime
import logging
from config import Config
from utils.supabase_client import SupabaseStorage
from utils.deepgram_client import DeepgramTranscriber
import io
import numpy as np

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s"
)
logger = logging.getLogger("discord_transcriber")

# Python 3.14 compatibility: ensure a current event loop exists before Bot() init
try:
    asyncio.get_event_loop()
except RuntimeError:
    asyncio.set_event_loop(asyncio.new_event_loop())

intents = discord.Intents.default()
intents.voice_states = True
intents.message_content = True
bot = commands.Bot(command_prefix='!', intents=intents)

# Global state
active_sessions = {}
joining_channels = set()
supabase = SupabaseStorage()
deepgram = DeepgramTranscriber()

def non_bot_member_count(channel: discord.VoiceChannel) -> int:
    return len([member for member in channel.members if not member.bot])

@bot.event
async def on_ready():
    logger.info("HeavyHaul Bot online - monitoring %s channels", len(bot.guilds[0].voice_channels))
    logger.info("Guild: %s", bot.guilds[0].name)
    await monitor_channels()

@bot.event
async def on_voice_state_update(member, before, after):
    """Auto join/leave logic"""
    if member.bot: 
        return
    
    guild = member.guild
    channel = after.channel if after else before.channel
    
    if isinstance(channel, discord.VoiceChannel):
        # Channel went from empty → occupied (first user)
        if non_bot_member_count(channel) == 1 and channel.id not in active_sessions:
            await auto_join_channel(channel)
        
        # Channel emptied (last user left)
        elif non_bot_member_count(channel) == 0 and channel.id in active_sessions:
            logger.info("No users left in %s - stopping session", channel.name)
            await finalize_session(channel.id)

async def monitor_channels():
    """Initial scan of all voice channels"""
    guild = bot.guilds[0]
    for channel in guild.voice_channels:
        if non_bot_member_count(channel) > 0 and channel.id not in active_sessions:
            await auto_join_channel(channel)

async def auto_join_channel(channel):
    """Bot joins channel and starts recording"""
    if channel.id in joining_channels:
        logger.info("Join already in progress for %s", channel.name)
        return

    joining_channels.add(channel.id)
    async def cleanup_failed_join():
        try:
            current_voice_client = bot.guilds[0].voice_client
            if current_voice_client and current_voice_client.is_connected():
                await current_voice_client.disconnect(force=True)
        except Exception as disconnect_error:
            logger.warning("Cleanup disconnect failed for %s: %s", channel.name, disconnect_error)

        if channel.id in active_sessions:
            del active_sessions[channel.id]

    try:
        # Check if already connected to this guild
        existing_voice_client = bot.guilds[0].voice_client
        if existing_voice_client:
            if existing_voice_client.channel and existing_voice_client.channel.id == channel.id and existing_voice_client.is_connected():
                logger.info("Already connected to %s", channel.name)
                return
            await existing_voice_client.disconnect(force=True)
        
        voice_client = await channel.connect(timeout=30.0, reconnect=True)
        if not voice_client or not voice_client.is_connected():
            raise RuntimeError("Voice connection not established")

        session_id = f"{channel.name}_{int(datetime.now().timestamp())}"
        
        active_sessions[channel.id] = {
            'voice_client': voice_client,
            'channel': channel,
            'session_id': session_id,
            'start_time': datetime.now(),
            'audio_buffer': b""  # Raw PCM data
        }
        
        # CORRECT recording method - NO 'after' parameter
        sink = discord.sinks.WaveSink()
        voice_client.start_recording(sink, finished_callback, channel.id)
        
        logger.info("Started recording %s (Session: %s)", channel.name, session_id)
        
    except asyncio.TimeoutError:
        logger.error(
            "Failed to join %s: voice connection timed out after 30s (Discord voice handshake did not complete)",
            channel.name
        )
        await cleanup_failed_join()
    except discord.errors.ConnectionClosed as e:
        if getattr(e, "code", None) == 4017:
            logger.error(
                "Failed to join %s: Discord closed voice websocket with code 4017 (voice encryption/protocol requirement)",
                channel.name
            )
        else:
            logger.exception("Failed to join %s: %s", channel.name, e)
        await cleanup_failed_join()
    except Exception as e:
        logger.exception("Failed to join %s: %s", channel.name, e)
        await cleanup_failed_join()
    finally:
        joining_channels.discard(channel.id)

def finished_callback(sink, channel_id):
    """Called when recording finishes"""
    asyncio.create_task(process_audio_task(sink, channel_id))

async def process_audio_task(sink, channel_id):
    """Process recorded audio → Deepgram → Supabase"""
    try:
        session = active_sessions[channel_id]
        session_id = session['session_id']
        channel_name = session['channel'].name
        
        # Save audio from sink
        audio_file = f"temp/{session_id}_{channel_id}.wav"
        os.makedirs("temp", exist_ok=True)
        
        # Extract audio data from sink
        pcm_data = sink.audio_data.getvalue()
        
        # Convert PCM to WAV (mock for now - proper conversion needed)
        with open(audio_file, 'wb') as f:
            f.write(pcm_data)
        
        logger.info("Saved audio: %s", audio_file)
        
        # Transcribe with Deepgram Nova-3
        session_data = await deepgram.transcribe_batch(audio_file, channel_name)
        
        # Upload audio to Supabase
        with open(audio_file, 'rb') as f:
            await supabase.upload_audio(channel_id, session_id, f.read())
        
        # Add metadata
        session_data.update({
            'session_id': session_id,
            'channel_id': str(channel_id),
            'channel_name': channel_name,
            'duration_seconds': int((datetime.now() - session['start_time']).total_seconds()),
            'created_at': datetime.now().isoformat()
        })
        
        # Save to database
        await supabase.save_transcript(session_data)
        
        # Cleanup
        os.remove(audio_file)
        
        logger.info("Saved %s - %s words", session_id, session_data.get('word_count', 0))
        
    except Exception as e:
        logger.exception("Processing failed: %s", e)

async def finalize_session(channel_id):
    """Process and cleanup when channel empties"""
    if channel_id not in active_sessions:
        return
        
    session = active_sessions[channel_id]
    voice_client = session['voice_client']
    
    # Stop recording first
    if voice_client.recorder and voice_client.recorder.recording:
        voice_client.stop_recording()
        await asyncio.sleep(2)  # Wait for callback
    
    # Disconnect
    await voice_client.disconnect()
    
    logger.info("Finalized %s session", session['channel'].name)
    del active_sessions[channel_id]

@bot.command()
async def test(ctx):
    """Test command"""
    await ctx.send("✅ Bot working! Check terminal.")

if __name__ == "__main__":
    bot.run(Config.DISCORD_TOKEN)
