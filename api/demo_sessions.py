"""Generate local demo credentials; never commit/share session file publicly."""
import json
import secrets
from datetime import datetime,timedelta,timezone
from database.seed import seed_demo_data, DEMO_USERS
from api.read_api import SESSION_PATH

if __name__=='__main__':
    seed_demo_data()
    if SESSION_PATH.exists():
        print('Session file already exists. Delete it manually only to rotate all tokens.')
    else:
        expiry=(datetime.now(timezone.utc)+timedelta(days=7)).isoformat()
        sessions={secrets.token_urlsafe(32):{'user_id':u[0],'expires_at':expiry} for u in DEMO_USERS}
        with SESSION_PATH.open('x',encoding='utf-8') as f: json.dump(sessions,f,indent=2)
        print('Local session file created. Keep private:',SESSION_PATH.name)
