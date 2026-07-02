from supabase import create_client, Client
from app.core.config import settings

# Initialize Supabase client
# Uses service role key or anon key loaded via our settings
supabase: Client = create_client(settings.SUPABASE_URL, settings.SUPABASE_KEY)
