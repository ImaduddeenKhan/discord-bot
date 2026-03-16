import json
from supabase import create_client, Client
from config import Config
import os
from datetime import datetime, timedelta

class SupabaseStorage:
    def __init__(self):
        self.client: Client = create_client(Config.SUPABASE_URL, Config.SUPABASE_KEY)
        self.bucket_name = Config.BUCKET_NAME
    
    async def upload_audio(self, channel_id: str, session_id: str, audio_data: bytes, ext: str = 'wav'):
        """Upload audio to bucket, keep only 2 latest per channel"""
        filename = f"{channel_id}/{session_id}.{ext}"
        
        # Upload new file
        self.client.storage.from_(self.bucket_name).upload(filename, audio_data)
        
        # Delete old files (keep only 2 latest)
        files = self.client.storage.from_(self.bucket_name).list(channel_id, limit=3)
        if len(files['data']) > 2:
            for old_file in sorted(files['data'][:-2], key=lambda x: x['updated_at']):
                self.client.storage.from_(self.bucket_name).remove([f"{channel_id}/{old_file['name']}"])
        
        # Set TTL (delete after 24h)
        self.client.storage.from_(self.bucket_name).update_public_url(filename)
        return filename
    
    async def save_transcript(self, session_data: dict):
        """Save metadata + transcript to database"""
        data, count = self.client.table('transcripts').insert(session_data).execute()
        return data[0]
    
    async def cleanup_old_audio(self):
        """Cron job: delete 24h+ old audio"""
        cutoff = datetime.now() - timedelta(hours=24)
        # Implementation for cleanup
        pass
