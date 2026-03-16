import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    DISCORD_TOKEN = os.getenv('DISCORD_TOKEN')
    DEEPGRAM_KEY = os.getenv('DEEPGRAM_KEY')
    SUPABASE_URL = os.getenv('SUPABASE_URL')
    SUPABASE_KEY = os.getenv('SUPABASE_KEY')
    BUCKET_NAME = os.getenv('BUCKET_NAME', 'heavyhaul-audio')
    
    # Deepgram settings
    DEEPGRAM_MODEL = "nova-3-general"
    DEEPGRAM_LANGUAGE = "es"
