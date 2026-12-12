import os, time, secrets, threading, subprocess, re, tempfile, shutil
from pathlib import Path
from flask import Flask, render_template, request, session, jsonify, redirect, make_response
from werkzeug.serving import make_server
import instaloader

BASE = Path.home()/'.instagram-downloader'
BASE.mkdir(mode=0o700, exist_ok=True)
ANDROID = False
BOOT_TOKEN = None
SERVER = None
START_LOCK = threading.Lock()
KEY = BASE/'secret'
if not KEY.exists():
    KEY.write_text(secrets.token_hex(32)); KEY.chmod(0o600)
app = Flask(__name__)
app.secret_key = KEY.read_text()
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Strict', PERMANENT_SESSION_LIFETIME=__import__('datetime').timedelta(days=30))
ROOT = Path(os.environ.get('IG_DOWNLOAD_DIR', str(Path.home()/'storage/shared/Pictures/Instagram Downloads')))
lock = threading.RLock()
loader = None
owner = None
status = {'running':False,'done':0,'total':0,'message':'Ready','errors':0}

def new_loader():
    return instaloader.Instaloader(download_pictures=True, download_videos=True, download_video_thumbnails=False, download_geotags=False, download_comments=False, save_metadata=False, post_metadata_txt_pattern='', storyitem_metadata_txt_pattern='', filename_pattern='{date_utc}_UTC')

def session_path(name):
    return BASE/(name.lower()+'.session')

def authorized():
    return owner is not None and session.get('owner') == owner

def finish_login(l, name):
    global loader, owner
    # The caller has already verified the account with test_login().
    # Instaloader requires a verified username to save a session.
    name = name.lower()
    l.context.username = name
    p = session_path(name)
    l.save_session_to_file(str(p))
    p.chmod(0o600)
    if ANDROID:
        (BASE/'active_user').write_text(name)
    loader, owner = l, name
    session.clear()
    session.permanent = True
    session['owner'] = owner
    return jsonify(ok=True)

@app.before_request
def guard():
    if ANDROID:
        if request.path == '/_start' and secrets.compare_digest(request.args.get('token',''), BOOT_TOKEN):
            response = make_response(redirect('/')); response.set_cookie('vault_access', BOOT_TOKEN, httponly=True, samesite='Strict'); return response
        if not secrets.compare_digest(request.cookies.get('vault_access',''), BOOT_TOKEN):
            return 'Forbidden',403
    if request.method=='POST':
        if not secrets.compare_digest(str(session.get('csrf','')),str(request.headers.get('X-CSRF-Token',''))) or not session.get('csrf'):
            return jsonify(error='Reload the page and try again.'),403

@app.get('/')
def home():
    global loader,owner
    with lock:
        name=session.get('owner')
        if ANDROID and not name and (BASE/'active_user').exists():
            name=(BASE/'active_user').read_text().strip()
            if name: session['owner']=name
        if name and not owner and re.fullmatch(r'[a-z0-9._]{1,30}',name):
            try:
                l=new_loader(); l.load_session_from_file(name,str(session_path(name)))
                if (l.test_login() or '').lower()==name: loader,owner=l,name
            except Exception: pass
        session.setdefault('csrf',secrets.token_hex(24))
        return render_template('index.html',owner=owner if authorized() else None,csrf=session['csrf'],root=str(ROOT))

@app.post('/login')
def login():
    with lock:
        if status['running']:
            return jsonify(error='Download in progress'),409
        if authorized():
            return jsonify(error='Sign out before changing accounts.'),409
        data = request.get_json(silent=True)
        value = data.get('sessionid') if isinstance(data, dict) else None
        if not isinstance(value, str):
            return jsonify(error='Invalid sessionid'),400
        value = value.strip()
        # Accept the cookie value as pasted, not a complete Cookie header.
        if not value or len(value) > 4096 or not re.fullmatch(r'[A-Za-z0-9%._~:+/=\-]+', value):
            return jsonify(error='Invalid sessionid'),400
        l = new_loader()
        try:
            # Use Instaloader's supported session API. The account identity
            # is not trusted until Instagram confirms it via test_login().
            l.load_session('', {'sessionid': value, 'csrftoken': ''})
            actual = l.test_login()
            if not isinstance(actual, str) or not re.fullmatch(r'[a-zA-Z0-9._]{1,30}', actual):
                return jsonify(error='Invalid sessionid'),400
        except Exception:
            # Never return an exception containing sensitive request details.
            return jsonify(error='Invalid sessionid'),400
        try:
            return finish_login(l, actual)
        except (OSError, instaloader.exceptions.InstaloaderException):
            return jsonify(error='Could not save session on this device'),500

@app.post('/logout')
def logout():
    global loader,owner
    with lock:
        if not authorized(): return jsonify(error='Not signed in'),401
        if status['running']: return jsonify(error='Wait for download to finish'),409
        if ANDROID: (BASE/'active_user').unlink(missing_ok=True)
        session_path(owner).unlink(missing_ok=True); loader=owner=None; session.clear(); return jsonify(ok=True)

def scan(path):
    for f in path.iterdir():
        if f.is_file() and f.suffix.lower() in ('.jpg','.jpeg','.png','.mp4'):
            try: subprocess.run(['termux-media-scan',str(f)],timeout=10,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            except (OSError,subprocess.TimeoutExpired): pass

def worker(l,name,kind):
    try:
        target=Path(tempfile.mkdtemp(dir=BASE)) if ANDROID else ROOT/kind.capitalize(); target.mkdir(parents=True,exist_ok=True)
        profile=instaloader.Profile.from_username(l.context,name)
        if kind=='stories':
            items=[item for story in l.get_stories(userids=[profile.userid]) for item in story.get_items() if item.owner_id==profile.userid]
        elif kind=='reels': items=[p for p in profile.get_reels() if p.owner_id==profile.userid]
        else: items=[p for p in profile.get_posts() if p.owner_id==profile.userid and getattr(p,'product_type',None)!='clips']
        with lock: status.update(total=len(items),message='Starting downloads')
        l.dirname_pattern=str(target)
        # StoryItem does not require a shortcode in its filename.
        # Instaloader's formatter uses the configured pattern at download time.
        for i,item in enumerate(items,1):
            with lock: status['message']=f'Downloading {i}/{len(items)}...'
            try:
                # Fresh staging directory per item. Gallery publication occurs immediately.
                l.dirname_pattern=str(target)
                if kind=='stories': l.download_storyitem(item,target=str(target))
                else: l.download_post(item,target=str(target))
                if ANDROID:
                    from java import jclass
                    gallery=jclass('com.instagramvault.app.Gallery')
                    for f in sorted(target.iterdir()):
                        if f.is_file() and f.suffix.lower() in ('.jpg','.jpeg','.png','.mp4'):
                            gallery.publish(str(f),kind.capitalize(),name+'_'+f.name)
                            f.unlink()
            except Exception as e:
                with lock: status['errors']+=1; status['last_error']=str(e)
                if '429' in str(e) or 'login_required' in str(e).lower(): raise
            if ANDROID:
                for f in target.iterdir():
                    if f.is_file(): f.unlink()
            with lock: status['done']=i
            if i<len(items): time.sleep(5)
        if not ANDROID: scan(target)
        with lock: status['message']='Finished' if not status['errors'] else 'Finished with errors'
    except Exception as e:
        with lock: status['message']='Stopped: '+str(e)
    finally:
        if ANDROID and 'target' in locals(): shutil.rmtree(target,ignore_errors=True)
        with lock: status['running']=False

@app.post('/download/<kind>')
def download(kind):
    with lock:
        if not authorized(): return jsonify(error='Not signed in'),401
        if kind not in ('reels','posts','stories'): return jsonify(error='Unknown category'),400
        if status['running']: return jsonify(error='Already downloading'),409
        status.clear(); status.update(running=True,done=0,total=0,message='Finding your media...',errors=0)
        threading.Thread(target=worker,args=(loader,owner,kind),daemon=True).start(); return jsonify(ok=True)

@app.get('/status')
def progress():
    with lock:
        if not authorized(): return jsonify(error='Not signed in'),401
        return jsonify(status)

def start_android(files_dir):
    global BASE, ROOT, ANDROID, BOOT_TOKEN, SERVER
    with START_LOCK:
        if SERVER is None:
            ANDROID=True
            BASE=Path(files_dir)/'vault'; BASE.mkdir(mode=0o700,exist_ok=True)
            key=BASE/'secret'
            if not key.exists(): key.write_text(secrets.token_hex(32)); key.chmod(0o600)
            app.secret_key=key.read_text()
            ROOT='Gallery / Instagram Downloads (Pictures and Movies)'
            BOOT_TOKEN=secrets.token_urlsafe(32)
            SERVER=make_server('127.0.0.1',0,app,threaded=True)
            threading.Thread(target=SERVER.serve_forever,daemon=True).start()
        return f'http://127.0.0.1:{SERVER.server_port}/_start?token={BOOT_TOKEN}'

if __name__=='__main__': app.run(host='127.0.0.1',port=5000,debug=False,threaded=True)
