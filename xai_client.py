import os
import base64
import requests
import json
import time
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import config

def validate_token(token):
    """
    Validates the xAI API Key/Token by making a quick call to the /v1/models endpoint.
    """
    if not token:
        return False
    if token.startswith("mock_"):
        return True # Mock token is always valid
        
    try:
        response = requests.get(
            "https://api.x.ai/v1/models",
            headers={"Authorization": f"Bearer {token}"},
            timeout=10
        )
        return response.status_code == 200
    except Exception as e:
        print(f"Token validation error: {e}")
        return False

def _get_base64_image(image_path):
    """
    Reads a local image file and returns its Base64 data URI string.
    """
    ext = Path(image_path).suffix.lower()
    mime_type = "image/png"
    if ext in [".jpg", ".jpeg"]:
        mime_type = "image/jpeg"
    elif ext == ".webp":
        mime_type = "image/webp"
        
    with open(image_path, "rb") as image_file:
        encoded = base64.b64encode(image_file.read()).decode("utf-8")
        
    return f"data:{mime_type};base64,{encoded}"

def generate_mock_image(prompt, aspect_ratio, mode="images"):
    """
    Generates a beautiful mock image using Pillow with custom colors and text.
    """
    # Parse aspect ratio dimensions
    ratio_width, ratio_height = 1, 1
    if ":" in aspect_ratio:
        try:
            parts = aspect_ratio.split(":")
            ratio_width = int(parts[0])
            ratio_height = int(parts[1])
        except ValueError:
            pass
            
    # Calculate target dimensions (e.g. fitting around 1024x1024 max)
    max_dim = 1024
    if ratio_width >= ratio_height:
        width = max_dim
        height = int(max_dim * (ratio_height / ratio_width))
    else:
        height = max_dim
        width = int(max_dim * (ratio_width / ratio_height))
        
    # Create gradient background
    img = Image.new("RGB", (width, height), color="#0f172a")
    draw = ImageDraw.Draw(img)
    
    # Draw a decorative border/circle gradient
    for i in range(min(width, height) // 2, 0, -10):
        color_val = int(255 * (i / (min(width, height) // 2)))
        # Neon gradient between cyan and purple
        r = int(79 + (170 - 79) * (1 - i / (min(width, height) // 2)))
        g = int(70 + (242 - 70) * (1 - i / (min(width, height) // 2)))
        b = int(229 + (254 - 229) * (1 - i / (min(width, height) // 2)))
        
        draw.ellipse(
            [width//2 - i, height//2 - i, width//2 + i, height//2 + i],
            outline=(r, g, b),
            width=2
        )
        
    # Draw simple text
    title = f"Grok Studio Mock Generator ({mode.upper()})"
    details = f"Prompt: {prompt}\nAspect Ratio: {aspect_ratio}\nModel: grok-imagine-image-quality\nTimestamp: {time.strftime('%Y-%m-%d %H:%M:%S')}"
    
    # Draw text in the middle
    # Try using default font
    draw.text((30, 30), title, fill="#00f2fe", font=None)
    draw.text((30, 80), details, fill="#e2e8f0", font=None)
    
    # Save the file
    unique_id = f"{int(time.time())}_{os.urandom(4).hex()}"
    filename = f"{mode}_{unique_id}.png"
    
    if mode == "images":
        target_dir = config.IMAGES_DIR
    elif mode == "edits":
        target_dir = config.EDITS_DIR
    else:
        target_dir = config.UPLOADS_DIR
        
    dest_path = target_dir / filename
    img.save(dest_path)
    
    return str(dest_path), filename

def generate_mock_video(prompt, duration, aspect_ratio):
    """
    Generates a mock video using a pre-encoded 1KB tiny playable MP4 file.
    """
    TINY_MP4_BASE64 = (
        "AAAAIGZ0eXBpc29tAAACAGlzb21pc28yYXZjMW1wNDEAAAAIZnJlZQAAAr9tZGF0AAACoAYF//+///"
        "AAAAMmF2Y0MBZAAK/+EAGWdkAAqs2V+WXAWyAAADAAIAAAMAYB4kSywBAAZo6+PLIsAAAAAYc3R0cw"
        "AAAAAAAAABAAAAAQAAAgAAAAAcc3RzYwAAAAAAAAABAAAAAQAAAAEAAAABAAAAFHN0c3oAAAAAAA"
        "ACtwAAAAEAAAAUc3RjbwAAAAAAAAABAAAAMAAAAGJ1ZHRhAAAAWm1ldGEAAAAAAAAAIWhkbHIAAA"
        "AAAAAAG1kaXJhcHBsAAAAAAAAAAAAAAAALWlsc3QAAAAlqXRvbwAAAB1kYXRhAAAAAQAAAABMYXZm"
        "NTQuNjMuMTA0"
    )
    video_data = base64.b64decode(TINY_MP4_BASE64)
    
    unique_id = f"{int(time.time())}_{os.urandom(4).hex()}"
    filename = f"video_{unique_id}.mp4"
    dest_path = config.VIDEOS_DIR / filename
    
    with open(dest_path, "wb") as f:
        f.write(video_data)
        
    return str(dest_path), filename

# Global job store for tracking async tasks (especially video generations)
# format: { job_id: { "status": "...", "progress": X, "result": "...", "error": "...", "created_at": ... } }
JOBS_STORE = {}

def create_video_job(prompt, duration, aspect_ratio, token, start_image_path, mock_mode=False):
    """
    Creates a video generation job and starts it.
    Returns the job dictionary.
    """
    job_id = f"job_{int(time.time())}_{os.urandom(4).hex()}"
    
    job_data = {
        "job_id": job_id,
        "type": "video",
        "status": "queued",
        "progress": 5,
        "prompt": prompt,
        "duration": duration,
        "aspect_ratio": aspect_ratio,
        "created_at": time.time(),
        "mock_mode": mock_mode,
        "token": token,
        "start_image_path": start_image_path,
        "xai_request_id": None,
        "result_file": None,
        "result_filename": None,
        "error": None
    }
    
    JOBS_STORE[job_id] = job_data
    
    if mock_mode or token.startswith("mock_"):
        # Simulated async task, nothing to call immediately.
        # Progression will be calculated dynamically on check.
        pass
    else:
        # Trigger real xAI Video Generation
        try:
            base64_img = _get_base64_image(start_image_path)
            
            headers = {
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json"
            }
            
            payload = {
                "model": "grok-imagine-video",
                "prompt": prompt,
                "image": base64_img,
                "duration": int(duration),
                "aspect_ratio": aspect_ratio
            }
            
            response = requests.post(
                "https://api.x.ai/v1/videos/generations",
                headers=headers,
                json=payload,
                timeout=30
            )
            
            if response.status_code != 200:
                job_data["status"] = "failed"
                job_data["error"] = f"xAI API Error: {response.status_code} - {response.text}"
            else:
                resp_json = response.json()
                # Assuming response format returns a request_id for polling
                xai_req_id = resp_json.get("request_id") or resp_json.get("id")
                if not xai_req_id:
                    # In case they immediately return video (unlikely for video but let's be safe)
                    video_url = resp_json.get("video_url") or resp_json.get("url")
                    if video_url:
                        # Direct complete
                        job_data["status"] = "processing"
                        job_data["xai_request_id"] = "completed_direct"
                        job_data["result_url"] = video_url
                    else:
                        job_data["status"] = "failed"
                        job_data["error"] = "Invalid API response structure: missing request_id or video_url"
                else:
                    job_data["xai_request_id"] = xai_req_id
                    job_data["status"] = "processing"
                    job_data["progress"] = 20
        except Exception as e:
            job_data["status"] = "failed"
            job_data["error"] = f"Connection error: {str(e)}"
            
    return job_data

def poll_video_job(job_id):
    """
    Checks the status of an active video job.
    Updates progress dynamically for mock mode, and queries the real xAI API for live mode.
    """
    if job_id not in JOBS_STORE:
        return {"status": "failed", "error": "Job not found"}
        
    job = JOBS_STORE[job_id]
    
    # If already completed or failed, return immediately
    if job["status"] in ["completed", "failed"]:
        return job
        
    elapsed = time.time() - job["created_at"]
    
    if job["mock_mode"] or job["token"].startswith("mock_"):
        # Mock mode progression
        if elapsed < 3:
            job["status"] = "queued"
            job["progress"] = 15
        elif elapsed < 7:
            job["status"] = "processing"
            job["progress"] = 50
        elif elapsed < 10:
            job["status"] = "downloading"
            job["progress"] = 85
        else:
            # Complete! Write the file
            try:
                file_path, filename = generate_mock_video(job["prompt"], job["duration"], job["aspect_ratio"])
                job["status"] = "completed"
                job["progress"] = 100
                job["result_file"] = file_path
                job["result_filename"] = filename
                
                # Write to metadata library
                save_library_metadata(
                    item_type="video",
                    prompt=job["prompt"],
                    model="grok-imagine-video (Mock)",
                    file_path=file_path,
                    filename=filename,
                    resolution=job["aspect_ratio"],
                    size_bytes=os.path.getsize(file_path)
                )
            except Exception as e:
                job["status"] = "failed"
                job["error"] = f"Failed to generate mock video file: {str(e)}"
    else:
        # Live mode polling
        xai_req_id = job["xai_request_id"]
        token = job["token"]
        
        if not xai_req_id:
            job["status"] = "failed"
            job["error"] = "Missing xAI Request ID"
            return job
            
        if xai_req_id == "completed_direct":
            # Direct URL download
            _download_and_complete_video(job)
            return job
            
        try:
            headers = {"Authorization": f"Bearer {token}"}
            # Make API poll request
            response = requests.get(
                f"https://api.x.ai/v1/videos/{xai_req_id}",
                headers=headers,
                timeout=10
            )
            
            if response.status_code != 200:
                # Retrying or failing
                job["status"] = "failed"
                job["error"] = f"Polling API error: {response.status_code} - {response.text}"
            else:
                resp_json = response.json()
                xai_status = resp_json.get("status", "processing")
                
                if xai_status == "done" or xai_status == "completed":
                    video_url = resp_json.get("video_url") or resp_json.get("url")
                    if video_url:
                        job["result_url"] = video_url
                        _download_and_complete_video(job)
                    else:
                        job["status"] = "failed"
                        job["error"] = "Job completed but no video URL returned from xAI"
                elif xai_status == "failed":
                    job["status"] = "failed"
                    job["error"] = resp_json.get("error", "Video generation failed at xAI server")
                else:
                    # Queued or processing
                    job["status"] = "processing"
                    # Increment progress slowly
                    job["progress"] = min(90, int(20 + elapsed * 5))
        except Exception as e:
            # We don't fail immediately on single request timeout/error, just report it or let it keep polling
            print(f"Polling connection issue: {e}")
            job["progress"] = min(90, job["progress"] + 2)
            
    return job

def _download_and_complete_video(job):
    """
    Helper to download the generated video from the URL and save it locally.
    """
    url = job.get("result_url")
    if not url:
        job["status"] = "failed"
        job["error"] = "Result URL empty"
        return
        
    try:
        job["status"] = "downloading"
        job["progress"] = 95
        
        response = requests.get(url, stream=True, timeout=30)
        if response.status_code != 200:
            job["status"] = "failed"
            job["error"] = f"Failed to download video file: HTTP {response.status_code}"
            return
            
        unique_id = f"{int(time.time())}_{os.urandom(4).hex()}"
        filename = f"video_{unique_id}.mp4"
        dest_path = config.VIDEOS_DIR / filename
        
        with open(dest_path, "wb") as f:
            for chunk in response.iter_content(chunk_size=8192):
                f.write(chunk)
                
        job["status"] = "completed"
        job["progress"] = 100
        job["result_file"] = str(dest_path)
        job["result_filename"] = filename
        
        # Write to metadata library
        save_library_metadata(
            item_type="video",
            prompt=job["prompt"],
            model="grok-imagine-video",
            file_path=str(dest_path),
            filename=filename,
            resolution=job["aspect_ratio"],
            size_bytes=os.path.getsize(dest_path)
        )
    except Exception as e:
        job["status"] = "failed"
        job["error"] = f"Error downloading video: {str(e)}"

def generate_image_t2i(token, prompt, aspect_ratio, mock_mode=False):
    """
    Generates an image from text. Supports Mock and Live mode.
    """
    if mock_mode or token.startswith("mock_"):
        file_path, filename = generate_mock_image(prompt, aspect_ratio, "images")
        
        save_library_metadata(
            item_type="image",
            prompt=prompt,
            model="grok-imagine-image-quality (Mock)",
            file_path=file_path,
            filename=filename,
            resolution=aspect_ratio,
            size_bytes=os.path.getsize(file_path)
        )
        return {"success": True, "file_path": file_path, "filename": filename, "mock": True}
        
    try:
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json"
        }
        
        payload = {
            "model": "grok-imagine-image-quality",
            "prompt": prompt,
            "n": 1,
            "aspect_ratio": aspect_ratio
        }
        
        response = requests.post(
            "https://api.x.ai/v1/images/generations",
            headers=headers,
            json=payload,
            timeout=30
        )
        
        if response.status_code != 200:
            return {"success": False, "error": f"xAI API Error: {response.status_code} - {response.text}"}
            
        resp_json = response.json()
        img_data = resp_json.get("data", [])
        if not img_data:
            return {"success": False, "error": "No image data returned from xAI API."}
            
        img_url = img_data[0].get("url")
        if not img_url:
            return {"success": False, "error": "No image URL returned from xAI API."}
            
        # Download image
        dl_response = requests.get(img_url, timeout=30)
        if dl_response.status_code != 200:
            return {"success": False, "error": "Failed to download generated image from xAI CDN."}
            
        unique_id = f"{int(time.time())}_{os.urandom(4).hex()}"
        filename = f"image_{unique_id}.png"
        dest_path = config.IMAGES_DIR / filename
        
        with open(dest_path, "wb") as f:
            f.write(dl_response.content)
            
        save_library_metadata(
            item_type="image",
            prompt=prompt,
            model="grok-imagine-image-quality",
            file_path=str(dest_path),
            filename=filename,
            resolution=aspect_ratio,
            size_bytes=len(dl_response.content)
        )
        
        return {"success": True, "file_path": str(dest_path), "filename": filename, "mock": False}
    except Exception as e:
        return {"success": False, "error": f"Connection exception: {str(e)}"}

def edit_image_i2i(token, prompt, upload_filename, aspect_ratio, mock_mode=False):
    """
    Edits an existing image based on prompt. Supports Mock and Live mode.
    """
    upload_path = config.UPLOADS_DIR / upload_filename
    if not upload_path.exists():
        return {"success": False, "error": "Uploaded source image not found on server."}
        
    if mock_mode or token.startswith("mock_"):
        # Pillow editing simulation
        try:
            with Image.open(upload_path) as base_img:
                # Convert to RGB if necessary
                if base_img.mode != "RGB":
                    base_img = base_img.convert("RGB")
                
                # Apply simulated filter (tint overlay)
                overlay = Image.new("RGB", base_img.size, color="#4f46e5")
                blended = Image.blend(base_img, overlay, alpha=0.3)
                
                draw = ImageDraw.Draw(blended)
                draw.rectangle([10, 10, blended.width - 10, blended.height - 10], outline="#00f2fe", width=3)
                
                title = "Grok Studio Mock Edit"
                details = f"Prompt: {prompt}\nTimestamp: {time.strftime('%Y-%m-%d %H:%M:%S')}"
                draw.text((20, 20), title, fill="#00f2fe", font=None)
                draw.text((20, 60), details, fill="#ffffff", font=None)
                
                unique_id = f"{int(time.time())}_{os.urandom(4).hex()}"
                filename = f"edit_{unique_id}.png"
                dest_path = config.EDITS_DIR / filename
                blended.save(dest_path)
                
                save_library_metadata(
                    item_type="edit",
                    prompt=prompt,
                    model="grok-imagine-image-quality (Mock)",
                    file_path=str(dest_path),
                    filename=filename,
                    resolution=aspect_ratio,
                    size_bytes=os.path.getsize(dest_path)
                )
                return {"success": True, "file_path": str(dest_path), "filename": filename, "mock": True}
        except Exception as e:
            return {"success": False, "error": f"Failed to simulate image editing: {str(e)}"}
            
    try:
        # Encode image to base64
        base64_img = _get_base64_image(upload_path)
        
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json"
        }
        
        payload = {
            "model": "grok-imagine-image-quality",
            "prompt": prompt,
            "images": [
                {
                    "type": "image_url",
                    "url": base64_img
                }
            ],
            "aspect_ratio": aspect_ratio
        }
        
        response = requests.post(
            "https://api.x.ai/v1/images/edits",
            headers=headers,
            json=payload,
            timeout=40
        )
        
        if response.status_code != 200:
            return {"success": False, "error": f"xAI API Error: {response.status_code} - {response.text}"}
            
        resp_json = response.json()
        img_data = resp_json.get("data", [])
        if not img_data:
            return {"success": False, "error": "No edit image data returned from xAI API."}
            
        img_url = img_data[0].get("url")
        if not img_url:
            return {"success": False, "error": "No edit image URL returned from xAI API."}
            
        # Download edited image
        dl_response = requests.get(img_url, timeout=30)
        if dl_response.status_code != 200:
            return {"success": False, "error": "Failed to download edited image from xAI CDN."}
            
        unique_id = f"{int(time.time())}_{os.urandom(4).hex()}"
        filename = f"edit_{unique_id}.png"
        dest_path = config.EDITS_DIR / filename
        
        with open(dest_path, "wb") as f:
            f.write(dl_response.content)
            
        save_library_metadata(
            item_type="edit",
            prompt=prompt,
            model="grok-imagine-image-quality",
            file_path=str(dest_path),
            filename=filename,
            resolution=aspect_ratio,
            size_bytes=len(dl_response.content)
        )
        
        return {"success": True, "file_path": str(dest_path), "filename": filename, "mock": False}
    except Exception as e:
        return {"success": False, "error": f"Connection exception: {str(e)}"}

def extract_prompt_from_image(token, upload_filename, mock_mode=False):
    """
    Extracts a text description/prompt from an uploaded image using a vision model.
    """
    upload_path = config.UPLOADS_DIR / upload_filename
    if not upload_path.exists():
        return {"success": False, "error": "Uploaded image not found on server."}
        
    if mock_mode or token.startswith("mock_"):
        # Simulate vision response
        time.sleep(1.5)
        mock_prompts = [
            "A futuristic neon cybercity with flying vehicles, glowing signs in Korean, reflection on wet streets, cinematic, Unreal Engine 5 render, highly detailed, cyberpunk style, night, 8k.",
            "A cute fluffy white kitten sitting in a basket full of colorful autumn leaves, soft warm lighting, shallow depth of field, high resolution, cozy atmosphere.",
            "Minimalist landscape painting of mountains at sunrise, warm colors, watercolor technique, serene aesthetic, clean lines, canvas texture."
        ]
        import random
        selected_prompt = random.choice(mock_prompts)
        selected_desc = f"An image analysis description of '{upload_filename}': It contains elements corresponding to: " + selected_prompt
        
        return {
            "success": True, 
            "description": selected_desc,
            "generation_prompt": selected_prompt,
            "mock": True
        }
        
    try:
        base64_img = _get_base64_image(upload_path)
        
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json"
        }
        
        # Use grok-2-vision-1212 or similar vision model
        # We will request JSON formatting for clean parsing
        payload = {
            "model": "grok-2-vision-1212",
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": base64_img
                            }
                        },
                        {
                            "type": "text",
                            "text": (
                                "Describe this image in detail. Then, write a text prompt that could "
                                "be used with an image generation AI (like Grok Imagine) to recreate a "
                                "similar image. Format your output strictly in JSON like: "
                                '{"description": "detailed description here", "generation_prompt": "recreation prompt here"}'
                            )
                        }
                    ]
                }
            ],
            "response_format": {"type": "json_object"},
            "temperature": 0.2
        }
        
        response = requests.post(
            "https://api.x.ai/v1/chat/completions",
            headers=headers,
            json=payload,
            timeout=30
        )
        
        if response.status_code != 200:
            # Try once without response_format json_object in case of strict model limitations
            payload.pop("response_format", None)
            payload["messages"][0]["content"][1]["text"] += " Make sure to respond with a valid JSON block."
            
            response = requests.post(
                "https://api.x.ai/v1/chat/completions",
                headers=headers,
                json=payload,
                timeout=30
            )
            
            if response.status_code != 200:
                return {"success": False, "error": f"xAI Vision API error: {response.status_code} - {response.text}"}
                
        resp_json = response.json()
        raw_content = resp_json["choices"][0]["message"]["content"]
        
        # Parse JSON from content
        try:
            parsed = json.loads(raw_content)
            desc = parsed.get("description", "No description generated.")
            gen_prompt = parsed.get("generation_prompt", "No prompt generated.")
        except Exception:
            # Fallback parser if LLM didn't output strictly clean JSON
            desc = raw_content
            gen_prompt = raw_content
            # Try to strip markdown if present
            if "```json" in raw_content:
                try:
                    inner_json = raw_content.split("```json")[1].split("```")[0].strip()
                    parsed = json.loads(inner_json)
                    desc = parsed.get("description", desc)
                    gen_prompt = parsed.get("generation_prompt", gen_prompt)
                except Exception:
                    pass
                    
        return {
            "success": True,
            "description": desc,
            "generation_prompt": gen_prompt,
            "mock": False
        }
    except Exception as e:
        return {"success": False, "error": f"Connection exception during Vision call: {str(e)}"}

def save_library_metadata(item_type, prompt, model, file_path, filename, resolution, size_bytes):
    """
    Saves item information to the global metadata.json library registry.
    """
    metadata_path = config.METADATA_FILE
    
    # Load existing
    records = []
    if metadata_path.exists():
        try:
            with open(metadata_path, "r", encoding="utf-8") as f:
                records = json.load(f)
        except Exception as e:
            print(f"Error reading metadata library, starting fresh: {e}")
            
    # Determine web paths (relative to templates/static serving)
    web_dir = f"/media/{item_type}s"
    if item_type == "edit":
        web_dir = "/media/edits"
        
    web_path = f"{web_dir}/{filename}"
    
    new_record = {
        "id": f"item_{int(time.time())}_{os.urandom(4).hex()}",
        "type": item_type,
        "prompt": prompt,
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "model": model,
        "file_path": file_path,
        "web_path": web_path,
        "resolution": resolution,
        "size_bytes": size_bytes
    }
    
    # Prepend new record so recent generations show up first
    records.insert(0, new_record)
    
    try:
        with open(metadata_path, "w", encoding="utf-8") as f:
            json.dump(records, f, indent=2, ensure_ascii=False)
    except Exception as e:
        print(f"Failed to write metadata library: {e}")
