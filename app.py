import os
import time
import requests
from functools import wraps
from flask import Flask, render_template, request, jsonify, redirect, url_for, session, send_from_directory
from werkzeug.utils import secure_filename
import config
import xai_client
import secrets
import hashlib
import base64
import json

def generate_pkce():
    verifier = secrets.token_urlsafe(64)
    sha256_hash = hashlib.sha256(verifier.encode('utf-8')).digest()
    challenge = base64.urlsafe_b64encode(sha256_hash).decode('utf-8').replace('=', '').replace('+', '-').replace('/', '_')
    return verifier, challenge

def parse_jwt(token):
    try:
        payload = token.split('.')[1]
        payload += '=' * (-len(payload) % 4)
        data = base64.b64decode(payload).decode('utf-8')
        return json.loads(data)
    except Exception:
        return {}

app = Flask(__name__)
app.secret_key = config.SECRET_KEY

# Ensure we have the folder structure
os.makedirs(config.IMAGES_DIR, exist_ok=True)
os.makedirs(config.EDITS_DIR, exist_ok=True)
os.makedirs(config.VIDEOS_DIR, exist_ok=True)
os.makedirs(config.UPLOADS_DIR, exist_ok=True)

# Helper to check if user is logged in
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user" not in session:
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated_function

@app.route("/login", methods=["GET", "POST"])
def login():
    # If already logged in, go to home
    if "user" in session:
        return redirect(url_for("index"))
        
    error = None
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        token = request.form.get("xai_token", "").strip()
        
        # Determine if they are trying to log in using a direct token
        if token:
            # If it's a copy-pasted mock OAuth token, extract the username from it
            if token.startswith("mock_token_"):
                parts = token.split("_")
                if len(parts) >= 3:
                    username = parts[2]
            
            # Validate token against xAI API
            if token.startswith("mock_") or xai_client.validate_token(token):
                if not username:
                    username = f"User_{token[-6:]}" if len(token) > 6 else "GuestUser"
                session["user"] = {
                    "username": username,
                    "avatar_url": f"https://api.dicebear.com/7.x/bottts/svg?seed={username}",
                    "provider": "direct_token"
                }
                session["xai_token"] = token
                # Set default mock mode for this session based on config, unless overridden
                session["mock_mode"] = token.startswith("mock_") or config.DEFAULT_MOCK_MODE
                return redirect(url_for("index"))
            else:
                error = "유효하지 않은 xAI 토큰/API 키이거나 연결할 수 없습니다."
        else:
            error = "토큰이나 API 키를 입력해 주세요."
            
    # Generate PKCE verifier, challenge, state and nonce for xAI OAuth flow
    verifier, challenge = generate_pkce()
    state = secrets.token_urlsafe(16)
    nonce = secrets.token_urlsafe(16)
    
    session["pkce_verifier"] = verifier
    session["oauth_state"] = state
    session["oauth_nonce"] = nonce
    
    # Construct the sign-in redirect URL for accounts.x.ai
    import urllib.parse
    redirect_uri = "http://127.0.0.1:38769/callback"
    scope = "openid profile email offline_access grok-cli:access api:access"
    
    return_to = (
        f"/oauth2/consent?response_type=code"
        f"&client_id=b1a00492-073a-47ea-816f-4c329264a828"
        f"&redirect_uri={urllib.parse.quote(redirect_uri)}"
        f"&scope={urllib.parse.quote(scope)}"
        f"&state={state}"
        f"&code_challenge={challenge}"
        f"&code_challenge_method=S256"
        f"&nonce={nonce}"
        f"&referrer=banana-grok"
    )
    
    real_oauth_url = (
        f"https://accounts.x.ai/sign-in?redirect=oauth2-provider"
        f"&return_to={urllib.parse.quote(return_to)}"
    )
    
    return render_template("login.html", error=error, real_oauth_url=real_oauth_url, default_mock_mode=config.DEFAULT_MOCK_MODE)

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

# --- MOCK OAUTH FLOW IMPLEMENTATION ---

@app.route("/mock-oauth/authorize")
def mock_oauth_authorize():
    # Renders the OAuth consent screen with the target username prefilled
    username = request.args.get("username", "GrokMockDev").strip()
    return render_template("mock_oauth.html", username=username)

@app.route("/mock-oauth/approve", methods=["POST"])
def mock_oauth_approve():
    # Simulates approval, generates a copyable token, and renders the success view
    action = request.form.get("action")
    username = request.form.get("username", "GrokMockDev").strip()
    if action == "approve":
        mock_token = f"mock_token_{username}_{os.urandom(4).hex()}"
        return render_template("mock_oauth.html", token=mock_token, username=username)
    else:
        return redirect(url_for("login", error="OAuth 인증을 거부했습니다."))

@app.route("/mock-oauth/token", methods=["POST"])
def mock_oauth_token():
    # Exchages auth code for a mock token
    code = request.json.get("code") if request.is_json else request.form.get("code")
    if code and code.startswith("mock_code_"):
        return jsonify({
            "access_token": f"mock_token_{os.urandom(12).hex()}",
            "token_type": "Bearer",
            "expires_in": 3600
        })
    return jsonify({"error": "invalid_grant"}), 400

@app.route("/mock-oauth/user")
def mock_oauth_user():
    # Returns mock user profile info
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer mock_token_"):
        return jsonify({
            "username": "GrokMockDev",
            "name": "모의 개발자 계정",
            "email": "developer@grok-studio.local",
            "avatar_url": "https://api.dicebear.com/7.x/bottts/svg?seed=GrokMockDev"
        })
    return jsonify({"error": "unauthorized"}), 401

@app.route("/callback")
def oauth_callback():
    code = request.args.get("code")
    state = request.args.get("state")
    
    if not code:
        return redirect(url_for("login", error="OAuth 인증 코드가 유실되었습니다."))
        
    # Handle mock authorization code
    if code.startswith("mock_code_"):
        username = request.args.get("username", "GrokMockDev").strip()
        session["user"] = {
            "username": username,
            "name": f"{username} (모의 계정)",
            "avatar_url": f"https://api.dicebear.com/7.x/bottts/svg?seed={username}",
            "provider": "mock_oauth"
        }
        session["xai_token"] = f"mock_token_{username}_{os.urandom(4).hex()}"
        session["mock_mode"] = True # Force mock mode for mock oauth
        return redirect(url_for("index"))
        
    # Handle the real Grok (xAI) OAuth 2.0 PKCE code exchange
    try:
        token_response = requests.post(
            "https://accounts.x.ai/oauth2/token",
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            data={
                "grant_type": "authorization_code",
                "client_id": "b1a00492-073a-47ea-816f-4c329264a828",
                "code": code,
                "redirect_uri": "http://127.0.0.1:38769/callback",
                "code_verifier": session.get("pkce_verifier")
            },
            timeout=15
        )
        
        if token_response.status_code != 200:
            return redirect(url_for("login", error=f"Grok OAuth 토큰 교환 실패: {token_response.status_code} - {token_response.text}"))
            
        token_data = token_response.json()
        access_token = token_data.get("access_token")
        id_token = token_data.get("id_token")
        
        if not access_token:
            return redirect(url_for("login", error="Grok OAuth 토큰을 받아오지 못했습니다."))
            
        user_info = {}
        if id_token:
            user_info = parse_jwt(id_token)
            
        username = user_info.get("email") or user_info.get("name") or user_info.get("sub") or "GrokUser"
        
        session["user"] = {
            "username": username,
            "name": user_info.get("name") or username,
            "avatar_url": f"https://api.dicebear.com/7.x/bottts/svg?seed={username}",
            "provider": "grok_oauth"
        }
        session["xai_token"] = access_token
        session["mock_mode"] = False
        
        return redirect(url_for("index"))
    except Exception as e:
        # Fallback to GitHub OAuth if configured
        if config.OAUTH_PROVIDER == "github" and config.GITHUB_CLIENT_ID:
            try:
                token_response = requests.post(
                    "https://github.com/login/oauth/access_token",
                    headers={"Accept": "application/json"},
                    data={
                        "client_id": config.GITHUB_CLIENT_ID,
                        "client_secret": config.GITHUB_CLIENT_SECRET,
                        "code": code
                    },
                    timeout=15
                )
                
                if token_response.status_code != 200:
                    return redirect(url_for("login", error="GitHub 토큰 교환 실패"))
                    
                token_data = token_response.json()
                access_token = token_data.get("access_token")
                
                if not access_token:
                    return redirect(url_for("login", error="GitHub OAuth 토큰이 누락되었습니다."))
                    
                user_response = requests.get(
                    "https://api.github.com/user",
                    headers={"Authorization": f"Bearer {access_token}"},
                    timeout=10
                )
                
                if user_response.status_code != 200:
                    return redirect(url_for("login", error="GitHub 사용자 정보 호출 실패"))
                    
                gh_user = user_response.json()
                session["user"] = {
                    "username": gh_user.get("login"),
                    "name": gh_user.get("name") or gh_user.get("login"),
                    "avatar_url": gh_user.get("avatar_url"),
                    "provider": "github"
                }
                session["xai_token"] = config.DEFAULT_XAI_API_KEY
                session["mock_mode"] = not bool(config.DEFAULT_XAI_API_KEY)
                
                return redirect(url_for("index"))
            except Exception as ex:
                return redirect(url_for("login", error=f"GitHub OAuth 처리 오류: {str(ex)}"))
                
        return redirect(url_for("login", error=f"Grok OAuth 처리 오류: {str(e)}"))

# --- DASHBOARD & STATIC SERVING ---

@app.route("/")
@login_required
def index():
    # If mock_mode not in session, set to config default
    if "mock_mode" not in session:
        # If the token is mock or no default api key, force mock mode
        token = session.get("xai_token", "")
        session["mock_mode"] = token.startswith("mock_") or config.DEFAULT_MOCK_MODE
        
    return render_template("index.html", user=session["user"], mock_mode=session["mock_mode"])

@app.route("/media/<string:folder>/<string:filename>")
@login_required
def serve_media(folder, filename):
    """
    Securely serves files from the media library folders.
    """
    directory = None
    if folder == "images":
        directory = config.IMAGES_DIR
    elif folder == "edits":
        directory = config.EDITS_DIR
    elif folder == "videos":
        directory = config.VIDEOS_DIR
    elif folder == "uploads":
        directory = config.UPLOADS_DIR
        
    if not directory or not os.path.exists(directory / filename):
        return jsonify({"error": "File not found"}), 404
        
    return send_from_directory(directory, filename)

@app.route("/health")
def health():
    """
    Returns server health, current active mode and token status (keys obscured).
    """
    token = session.get("xai_token", "")
    token_status = "Not Set"
    if token:
        token_status = "Mock Token" if token.startswith("mock_") else "Configured (Obscured)"
        
    return jsonify({
        "status": "healthy",
        "mock_mode": session.get("mock_mode", config.DEFAULT_MOCK_MODE),
        "user_provider": session.get("user", {}).get("provider", "None"),
        "xai_token_state": token_status,
        "xai_default_configured": bool(config.DEFAULT_XAI_API_KEY)
    })

# --- CORE APIs ---

@app.route("/api/t2i", methods=["POST"])
@login_required
def api_t2i():
    prompt = request.form.get("prompt", "").strip()
    aspect_ratio = request.form.get("aspect_ratio", "1:1").strip()
    
    if not prompt:
        return jsonify({"success": False, "error": "프롬프트를 입력해 주세요."}), 400
        
    token = session.get("xai_token") or config.DEFAULT_XAI_API_KEY
    mock_mode = session.get("mock_mode", True)
    
    if not token and not mock_mode:
        return jsonify({"success": False, "error": "xAI API Key가 설정되지 않았습니다. 설정 탭에서 API Key를 입력하거나 Mock 모드를 활성화하세요."}), 400
        
    result = xai_client.generate_image_t2i(token, prompt, aspect_ratio, mock_mode=mock_mode)
    return jsonify(result)

@app.route("/api/i2i", methods=["POST"])
@login_required
def api_i2i():
    prompt = request.form.get("prompt", "").strip()
    aspect_ratio = request.form.get("aspect_ratio", "1:1").strip()
    
    if "image" not in request.files:
        return jsonify({"success": False, "error": "편집할 원본 이미지를 업로드해 주세요."}), 400
        
    file = request.files["image"]
    if file.filename == "":
        return jsonify({"success": False, "error": "선택된 파일이 없습니다."}), 400
        
    if not prompt:
        return jsonify({"success": False, "error": "편집 지시문(프롬프트)을 입력해 주세요."}), 400
        
    token = session.get("xai_token") or config.DEFAULT_XAI_API_KEY
    mock_mode = session.get("mock_mode", True)
    
    if not token and not mock_mode:
        return jsonify({"success": False, "error": "xAI API Key가 설정되지 않았습니다."}), 400
        
    # Save uploaded file using unique, safe filename
    timestamp = int(time.time())
    unique_id = os.urandom(4).hex()
    sec_filename = secure_filename(file.filename)
    filename = f"upload_{timestamp}_{unique_id}_{sec_filename}"
    upload_path = config.UPLOADS_DIR / filename
    file.save(upload_path)
    
    result = xai_client.edit_image_i2i(token, prompt, filename, aspect_ratio, mock_mode=mock_mode)
    return jsonify(result)

@app.route("/api/i2v", methods=["POST"])
@login_required
def api_i2v():
    prompt = request.form.get("prompt", "").strip()
    aspect_ratio = request.form.get("aspect_ratio", "16:9").strip()
    duration = request.form.get("duration", "5").strip() # 5, 10, or 15
    
    if "image" not in request.files:
        return jsonify({"success": False, "error": "동영상 시작 프레임 이미지를 업로드해 주세요."}), 400
        
    file = request.files["image"]
    if file.filename == "":
        return jsonify({"success": False, "error": "선택된 파일이 없습니다."}), 400
        
    if not prompt:
        return jsonify({"success": False, "error": "동영상 구도/동작 묘사 프롬프트를 입력해 주세요."}), 400
        
    token = session.get("xai_token") or config.DEFAULT_XAI_API_KEY
    mock_mode = session.get("mock_mode", True)
    
    if not token and not mock_mode:
        return jsonify({"success": False, "error": "xAI API Key가 설정되지 않았습니다."}), 400
        
    # Save upload
    timestamp = int(time.time())
    unique_id = os.urandom(4).hex()
    sec_filename = secure_filename(file.filename)
    filename = f"upload_{timestamp}_{unique_id}_{sec_filename}"
    upload_path = config.UPLOADS_DIR / filename
    file.save(upload_path)
    
    # Start asynchronous job
    job = xai_client.create_video_job(
        prompt=prompt,
        duration=duration,
        aspect_ratio=aspect_ratio,
        token=token,
        start_image_path=str(upload_path),
        mock_mode=mock_mode
    )
    
    return jsonify({"success": True, "job_id": job["job_id"], "status": job["status"]})

@app.route("/api/jobs/<string:job_id>", methods=["GET"])
@login_required
def api_job_status(job_id):
    """
    Polls the active state of an async video generation job.
    """
    job_status = xai_client.poll_video_job(job_id)
    return jsonify(job_status)

@app.route("/api/reverse-prompt", methods=["POST"])
@login_required
def api_reverse_prompt():
    if "image" not in request.files:
        return jsonify({"success": False, "error": "프롬프트를 추출할 이미지를 업로드해 주세요."}), 400
        
    file = request.files["image"]
    if file.filename == "":
        return jsonify({"success": False, "error": "선택된 파일이 없습니다."}), 400
        
    token = session.get("xai_token") or config.DEFAULT_XAI_API_KEY
    mock_mode = session.get("mock_mode", True)
    
    if not token and not mock_mode:
        return jsonify({"success": False, "error": "xAI API Key가 설정되지 않았습니다."}), 400
        
    # Save upload
    timestamp = int(time.time())
    unique_id = os.urandom(4).hex()
    sec_filename = secure_filename(file.filename)
    filename = f"upload_{timestamp}_{unique_id}_{sec_filename}"
    upload_path = config.UPLOADS_DIR / filename
    file.save(upload_path)
    
    result = xai_client.extract_prompt_from_image(token, filename, mock_mode=mock_mode)
    return jsonify(result)

@app.route("/api/library", methods=["GET"])
@login_required
def api_library():
    """
    Returns the list of items from metadata.json.
    """
    metadata_path = config.METADATA_FILE
    if not metadata_path.exists():
        return jsonify([])
        
    try:
        with open(metadata_path, "r", encoding="utf-8") as f:
            records = json_load_safely(f)
            return jsonify(records)
    except Exception as e:
        return jsonify({"error": f"Failed to load library: {str(e)}"}), 500

def json_load_safely(file_obj):
    import json
    try:
        return json.load(file_obj)
    except Exception:
        return []

@app.route("/api/settings/toggle-mode", methods=["POST"])
@login_required
def api_toggle_mode():
    """
    Enables/disables mock mode in the current session.
    """
    token = session.get("xai_token", "")
    req_json = request.json or {}
    enable_mock = req_json.get("mock_mode", True)
    
    # Force mock mode if the token is a mock token
    if token.startswith("mock_"):
        session["mock_mode"] = True
        return jsonify({"mock_mode": True, "forced": True})
        
    session["mock_mode"] = bool(enable_mock)
    return jsonify({"mock_mode": session["mock_mode"], "forced": False})

@app.route("/api/settings/update-key", methods=["POST"])
@login_required
def api_update_key():
    """
    Updates the session token/key in real time.
    """
    req_json = request.json or {}
    new_token = req_json.get("xai_token", "").strip()
    
    if not new_token:
        return jsonify({"success": False, "error": "토큰/API 키를 입력해 주세요."}), 400
        
    if new_token.startswith("mock_") or xai_client.validate_token(new_token):
        session["xai_token"] = new_token
        # Automatically toggle off mock mode if it's a real token, unless forced
        if not new_token.startswith("mock_"):
            session["mock_mode"] = False
        else:
            session["mock_mode"] = True
            
        return jsonify({
            "success": True, 
            "username": "Direct Token Developer" if not new_token.startswith("mock_") else "Mock Developer",
            "mock_mode": session["mock_mode"]
        })
    else:
        return jsonify({"success": False, "error": "유효하지 않은 API 키 또는 토큰입니다."}), 400

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=config.PORT, debug=True)
