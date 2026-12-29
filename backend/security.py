"""Individual principals, salted password hashes, revocation and DB-backed throttles."""
import base64,hashlib,hmac,json,os,secrets,time
from uuid import uuid4
from functools import lru_cache
from fastapi import Depends,HTTPException
from fastapi.security import HTTPBearer,HTTPAuthorizationCredentials
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from .db import User,AuthSession,AuthThrottle,Audit,now as timestamp
from .workspace import isolated_demo,DEMO_PASSWORDS,hosted_portfolio_requested
from .investigations.fixtures import ROLE_PASSWORDS as PORTFOLIO_ROLE_PASSWORDS, enabled as portfolio_enabled

SECRET=os.getenv('SESSION_SECRET') or secrets.token_hex(32)
DEMO=os.getenv('DEMO_MODE','true').lower()=='true' and not bool(os.getenv('VERCEL'))
ROLES={'requester','buyer','admin'}
SUBMISSION_PASSWORDS={'requester':'corvo-requester-demo'}
PORTFOLIO_GUEST_ID = "portfolio-public-requester"
PORTFOLIO_GUEST_PASSWORD = "corvo-portfolio-demo"
# These are public fixture credentials. Never use the operational role passwords.
PORTFOLIO_GUESTS = {
    "requester": (PORTFOLIO_GUEST_ID, PORTFOLIO_GUEST_PASSWORD),
    "buyer": ("portfolio-public-buyer", PORTFOLIO_ROLE_PASSWORDS["buyer"]),
    "admin": ("portfolio-public-admin", PORTFOLIO_ROLE_PASSWORDS["admin"]),
}


def _guest_roles(session):
    """Called only after verifying the hosted database and fixture marker."""
    if (os.getenv("CORVO_DISPOSABLE_ROLE_DEMO") == "true"
            and session.get_bind().engine.url.host == "127.0.0.1"):
        return PORTFOLIO_GUESTS
    return {"requester": PORTFOLIO_GUESTS["requester"]}


def seed_portfolio_guest(session):
    if not hosted_portfolio_requested() or not portfolio_enabled(session):
        return
    for role, (guest_id, _) in _guest_roles(session).items():
        if session.get(User, guest_id) is None:
            session.add(User(id=guest_id, role=role, payload={
                "type": "portfolio_guest", "name": f"Fictional demo {role}",
            }))

def submission_access():
    return not hosted_portfolio_requested() and (isolated_demo() or (DEMO and not os.getenv('VERCEL') and os.getenv('SUBMISSION_ACCESS','false').lower()=='true'))

def public_passwords():
    return DEMO_PASSWORDS if isolated_demo() else SUBMISSION_PASSWORDS

def portfolio_role_passwords(session):
    if not portfolio_enabled(session):
        return {}
    if hosted_portfolio_requested():
        if os.getenv("CORVO_PUBLIC_REQUESTER") != "true":
            return {}
        public = {}
        for role, (guest_id, password) in _guest_roles(session).items():
            guest = session.get(User, guest_id)
            if (guest and guest.role == role and guest.payload.get("type") == "portfolio_guest"
                    and guest.payload.get("enabled", True)):
                public[role] = password
        return public
    return PORTFOLIO_ROLE_PASSWORDS if DEMO and not isolated_demo() else {}

def registration_enabled():
    return not hosted_portfolio_requested() and os.getenv('PUBLIC_REGISTRATION','false').lower()=='true' and (DEMO or isolated_demo())

def account_allowed(account):
    # Public self-registration is not evidence of assessment authorization.
    # Owner-created individuals have an explicit scope, including legacy users.
    return DEMO or isolated_demo() or account.payload.get('type')!='individual' or 'access_scope' in account.payload or account.payload.get('provisioned_by_owner') is True
if hosted_portfolio_requested():
    passwords = [os.getenv(role.upper() + "_PASSWORD", "") for role in sorted(ROLES)]
    if (len(os.getenv("SESSION_SECRET", "")) < 32 or len(set(passwords)) != len(ROLES)
            or any(len(password) < 15 or password in (*PORTFOLIO_ROLE_PASSWORDS.values(), PORTFOLIO_GUEST_PASSWORD) for password in passwords)):
        raise RuntimeError("Configure a separate session secret and three private hosted portfolio passwords")
if not DEMO and (not os.getenv('SESSION_SECRET') or any(not os.getenv(r.upper()+'_PASSWORD') for r in ROLES)):
    raise RuntimeError('Production requires SESSION_SECRET and all three role passwords')
_sessions=None

class Principal(str):
    def __new__(cls,user_id,role,session_id='',access_scope='standard'):
        obj=str.__new__(cls,user_id); obj.role=role; obj.session_id=session_id; obj.access_scope=access_scope
        return obj

def configure_sessions(factory):
    global _sessions
    _sessions=factory

def role_of(actor): return getattr(actor,'role',str(actor))

def hash_password(password):
    salt=secrets.token_hex(16); iterations=600000
    value=hashlib.pbkdf2_hmac('sha256',password.encode(),bytes.fromhex(salt),iterations).hex()
    return f'pbkdf2_sha256${iterations}${salt}${value}'

def verify_password(password,stored):
    try:
        algorithm,iterations,salt,expected=stored.split('$')
        if algorithm!='pbkdf2_sha256' or not 100000<=int(iterations)<=2000000: return False
        actual=hashlib.pbkdf2_hmac('sha256',password.encode(),bytes.fromhex(salt),int(iterations)).hex()
        return hmac.compare_digest(actual,expected)
    except (ValueError,TypeError): return False

@lru_cache(maxsize=4)
def fallback_hash(name):
    password=os.getenv(name.upper()+'_PASSWORD','corvo-demo' if DEMO and name in ROLES else '')
    return hash_password(password or 'non-existent-account-no-login')

def authenticate(name,password):
    now=int(time.time()); name=name.lower().strip()
    failure=None; result=None
    with _sessions().begin() as s:
        # Atomic insertion and row locking make the throttle shared across
        # PostgreSQL function instances, including the first failed attempt.
        if s.bind.dialect.name=='postgresql':
            from sqlalchemy.dialects.postgresql import insert
        else:
            from sqlalchemy.dialects.sqlite import insert
        key=hashlib.sha256(name.encode()).hexdigest()
        s.execute(insert(AuthThrottle).values(id=key,failures=0,window_started=now).on_conflict_do_nothing(index_elements=['id']))
        throttle=s.scalar(select(AuthThrottle).where(AuthThrottle.id==key).with_for_update())
        if now-throttle.window_started>=900: throttle.failures=0; throttle.window_started=now
        if throttle.failures>=5:
            failure=HTTPException(429,'Too many failed attempts; retry after the 15-minute window',headers={'Retry-After':str(max(1,900-(now-throttle.window_started)))})
        else:
            account=s.get(User,name)
            stored=account.payload.get('password_hash') if account else None
            if not stored: stored=fallback_hash(name if name in ROLES else '__missing__')
            usable_credential=bool(account and (account.payload.get('password_hash') or (name in ROLES and account.payload.get('type')=='controlled_demo_account')))
            valid=verify_password(password,stored) and usable_credential
            # Explicit public submission access uses published demo credentials,
            # never exposes or substitutes the private operational passwords.
            if submission_access() and name in public_passwords() and account and account.payload.get('type') in {'controlled_demo_account','public_demo_role'}:
                valid=valid or hmac.compare_digest(password.encode(),public_passwords()[name].encode())
            if (account and account.role==name and account.payload.get('type')=='controlled_demo_account'
                    and name in PORTFOLIO_ROLE_PASSWORDS
                    and hmac.compare_digest(password.encode(),PORTFOLIO_ROLE_PASSWORDS[name].encode())
                    and not hosted_portfolio_requested() and name in portfolio_role_passwords(s)):
                valid=True
            if (hosted_portfolio_requested() and name in PORTFOLIO_GUESTS
                    and hmac.compare_digest(password.encode(), PORTFOLIO_GUESTS[name][1].encode())
                    and name in portfolio_role_passwords(s)):
                account = s.get(User, PORTFOLIO_GUESTS[name][0])
                valid = True
            if not account or account.payload.get('enabled',True) is False or not valid or not account_allowed(account):
                throttle.failures+=1
                failure=HTTPException(401,'Invalid credentials')
            else:
                throttle.failures=0; throttle.window_started=now
                sid=secrets.token_urlsafe(32); expires=now+28800
                s.add(AuthSession(id=sid,user_id=account.id,expires_at=expires,revoked=False))
                payload=base64.urlsafe_b64encode(json.dumps({'sub':account.id,'sid':sid,'exp':expires},separators=(',',':')).encode()).decode()
                signature=hmac.new(SECRET.encode(),payload.encode(),hashlib.sha256).hexdigest()
                result={'access_token':payload+'.'+signature,'token_type':'bearer','role':account.role,'user_id':account.id,'expires_in':28800}
        action='auth.login' if result else 'auth.throttled' if failure.status_code==429 else 'auth.failed'
        s.add(Audit(id=str(uuid4()),created_at=timestamp(),payload={'actor':name,'action':action,'details':{'role':result['role'] if result else None}}))
    # A raised exception inside the transaction would undo the failure counter.
    if failure: raise failure
    return result

bearer=HTTPBearer(auto_error=False)

def consume_rate_limit(actor,bucket,limit=60,window=60):
    """Persist a bounded-operation budget across workers and cold starts."""
    current=int(time.time())
    key='budget-'+hashlib.sha256((bucket+':'+str(actor)).encode()).hexdigest()
    with _sessions().begin() as s:
        if s.bind.dialect.name=='postgresql':
            from sqlalchemy.dialects.postgresql import insert
        else:
            from sqlalchemy.dialects.sqlite import insert
        s.execute(insert(AuthThrottle).values(id=key,failures=0,window_started=current).on_conflict_do_nothing(index_elements=['id']))
        row=s.scalar(select(AuthThrottle).where(AuthThrottle.id==key).with_for_update())
        if current-row.window_started>=window:
            row.failures=0;row.window_started=current
        limited=row.failures>=limit
        retry=max(1,window-(current-row.window_started))
        if not limited: row.failures+=1
    if limited: raise HTTPException(429,'Operation limit reached; retry after the current window',headers={'Retry-After':str(retry)})
def user(credentials:HTTPAuthorizationCredentials|None=Depends(bearer)):
    try:
        token=credentials.credentials if credentials else ''
        if len(token)>4096: raise ValueError()
        payload,signature=token.split('.')
        expected=hmac.new(SECRET.encode(),payload.encode(),hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature,expected): raise ValueError()
        value=json.loads(base64.urlsafe_b64decode(payload)); now=int(time.time())
        if value['exp']<=now: raise ValueError()
        with _sessions()() as s:
            session=s.get(AuthSession,value['sid']); account=s.get(User,value['sub'])
            if not session or session.user_id!=value['sub'] or session.revoked or session.expires_at<=now or not account or account.payload.get('enabled',True) is False or account.role not in ROLES or not account_allowed(account): raise ValueError()
            if account.payload.get("type") == "portfolio_guest" and (
                    not hosted_portfolio_requested()
                    or account.id != PORTFOLIO_GUESTS[account.role][0]
                    or account.role not in portfolio_role_passwords(s)):
                raise ValueError()
            return Principal(account.id,account.role,session.id,account.payload.get('access_scope','standard'))
    except SQLAlchemyError: raise HTTPException(503,'Authentication storage temporarily unavailable',headers={'Retry-After':'5'})
    except Exception: raise HTTPException(401,'Sign in required',headers={'WWW-Authenticate':'Bearer'})

def require(actor,*roles):
    if role_of(actor) not in roles: raise HTTPException(403,'Role not permitted')

def require_owner(actor):
    require(actor,'admin')
    if isolated_demo() or hosted_portfolio_requested():
        raise HTTPException(403,'Hosted fictional accounts cannot administer identities or replace master data')
    if getattr(actor,'access_scope','standard')=='evaluation':
        raise HTTPException(403,'Evaluator accounts cannot administer identities or replace assessment data')
