"""CLI: python -m app.manage create-owner email@example.com  (prompts for password, never argv/log)"""
import sys, getpass
from .db import SessionLocal, User, init_db
from .security import hash_password
from .main import get_user_settings

def main():
    if len(sys.argv)>=2 and sys.argv[1]=="create-owner":
        email=sys.argv[2].lower().strip() if len(sys.argv)>2 else input("Owner email: ").lower().strip()
        pw=getpass.getpass("Password (min 10 chars): ")
        if len(pw)<10: print("Password too short"); return 2
        init_db(); db=SessionLocal()
        if db.query(User).filter(User.email==email).first(): print("Already exists"); return 1
        u=User(email=email,password_hash=hash_password(pw)); db.add(u); db.flush(); get_user_settings(db,u.id); db.commit()
        print(f"Owner created: {email}"); return 0
    print("Usage: python -m app.manage create-owner [email]"); return 2

if __name__=="__main__": raise SystemExit(main())
