document.addEventListener("DOMContentLoaded", () => {
    // --- APP STATE ---
    let activeTab = "t2i";
    let activeVideoJobId = null;
    let videoPollInterval = null;
    let libraryData = [];

    // --- DOM ELEMENTS ---
    const navItems = document.querySelectorAll(".nav-item");
    const tabPanels = document.querySelectorAll(".tab-panel");
    const pageTitle = document.getElementById("page-title");
    const modeBadge = document.getElementById("mode-badge");
    const consoleLogs = document.getElementById("console-logs");
    const btnClearConsole = document.getElementById("btn-clear-console");
    
    // Settings elements
    const mockModeToggle = document.getElementById("mock-mode-toggle");
    const updateKeyForm = document.getElementById("update-key-form");
    const settingsTokenInput = document.getElementById("settings-token");
    const diagProvider = document.getElementById("diag-provider");
    const diagApiStatus = document.getElementById("diag-api-status");
    const diagTokenState = document.getElementById("diag-token-state");

    // Modal elements
    const galleryModal = document.getElementById("gallery-modal");
    const closeModal = document.getElementById("close-modal");
    const modalMediaView = document.getElementById("modal-media-view");
    const modalTypeBadge = document.getElementById("modal-type-badge");
    const modalPrompt = document.getElementById("modal-prompt");
    const modalDate = document.getElementById("modal-date");
    const modalModel = document.getElementById("modal-model");
    const modalResolution = document.getElementById("modal-resolution");
    const modalSize = document.getElementById("modal-size");
    const btnModalReusePrompt = document.getElementById("btn-modal-reuse-prompt");
    const btnModalDownload = document.getElementById("btn-modal-download");

    // --- LOGGER UTILITY ---
    function log(message, type = "info") {
        const timeStr = new Date().toLocaleTimeString();
        const line = document.createElement("div");
        line.className = `log-line ${type}`;
        line.innerText = `[${timeStr}] ${message}`;
        consoleLogs.appendChild(line);
        consoleLogs.scrollTop = consoleLogs.scrollHeight;
    }

    btnClearConsole.addEventListener("click", () => {
        consoleLogs.innerHTML = `<div class="log-line info">[SYSTEM] Console cleared.</div>`;
    });

    // --- TAB SYSTEM ---
    const pageTitles = {
        "t2i": "이미지 생성 (Text to Image)",
        "i2i": "이미지 편집 (Image to Image)",
        "i2v": "이미지 → 영상 (Image to Video)",
        "vision": "그림 → 프롬프트 추출 (Vision)",
        "library": "생성물 라이브러리 보관함",
        "settings": "웹 스튜디오 환경 설정 및 진단"
    };

    navItems.forEach(item => {
        item.addEventListener("click", () => {
            const tab = item.getAttribute("data-tab");
            switchTab(tab);
        });
    });

    function switchTab(tabId) {
        activeTab = tabId;
        
        // Update menu items
        navItems.forEach(btn => {
            if (btn.getAttribute("data-tab") === tabId) {
                btn.classList.add("active");
            } else {
                btn.classList.remove("active");
            }
        });

        // Update panels
        tabPanels.forEach(panel => {
            if (panel.getAttribute("id") === `panel-${tabId}`) {
                panel.classList.add("active");
            } else {
                panel.classList.remove("active");
            }
        });

        // Update title
        pageTitle.innerText = pageTitles[tabId] || "Grok Studio";
        log(`Switched to tab: ${pageTitles[tabId]}`);

        // If library tab is opened, reload gallery
        if (tabId === "library") {
            loadLibrary();
        }
    }

    // --- DRAG & DROP FILE PREVIEWS ---
    const dragBoxes = ["i2i", "i2v", "vision"];
    dragBoxes.forEach(boxId => {
        const dragArea = document.getElementById(`${boxId}-drag-area`);
        const fileInput = document.getElementById(`${boxId}-file`);
        const preview = document.getElementById(`${boxId}-preview`);

        if (!dragArea || !fileInput) return;

        // Trigger input click
        dragArea.addEventListener("click", (e) => {
            if (e.target !== fileInput) {
                fileInput.click();
            }
        });

        fileInput.addEventListener("change", () => {
            handleFileSelect(fileInput.files[0], dragArea, preview);
        });

        dragArea.addEventListener("dragover", (e) => {
            e.preventDefault();
            dragArea.classList.add("drag-over");
        });

        ["dragleave", "dragend"].forEach(type => {
            dragArea.addEventListener(type, () => {
                dragArea.classList.remove("drag-over");
            });
        });

        dragArea.addEventListener("drop", (e) => {
            e.preventDefault();
            dragArea.classList.remove("drag-over");
            const files = e.dataTransfer.files;
            if (files.length) {
                fileInput.files = files;
                handleFileSelect(files[0], dragArea, preview);
            }
        });
    });

    function handleFileSelect(file, dragArea, preview) {
        if (!file) return;
        if (!file.type.startsWith("image/")) {
            log(`파일 로드 실패: 이미지가 아닙니다 (${file.name})`, "error");
            alert("이미지 파일만 업로드할 수 있습니다.");
            return;
        }

        const reader = new FileReader();
        reader.onload = (e) => {
            preview.innerHTML = `<img src="${e.target.result}" alt="Preview">`;
            dragArea.classList.add("has-file");
            log(`파일 로드됨: ${file.name} (${Math.round(file.size / 1024)} KB)`);
        };
        reader.readAsDataURL(file);
    }

    // --- FORM SUBMISSIONS ---

    // 1. Text to Image (T2I)
    const t2iForm = document.getElementById("t2i-form");
    const t2iResult = document.getElementById("t2i-result");
    const btnT2i = document.getElementById("btn-generate-t2i");

    t2iForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const prompt = document.getElementById("t2i-prompt").value.trim();
        const aspect_ratio = document.querySelector('input[name="aspect_ratio"]:checked').value;

        // Set UI loading
        btnT2i.disabled = true;
        btnT2i.innerHTML = `<div class="spinner" style="width:16px;height:16px;border-width:2px;margin:0;"></div> <span>생성 중...</span>`;
        t2iResult.innerHTML = `
            <div class="loader-container">
                <div class="spinner"></div>
                <p>xAI Imagine 모델이 이미지를 그리고 있습니다...</p>
            </div>
        `;
        log(`T2I 생성 시작: "${prompt}" (비율: ${aspect_ratio})`);

        try {
            const formData = new FormData();
            formData.append("prompt", prompt);
            formData.append("aspect_ratio", aspect_ratio);

            const res = await fetch("/api/t2i", {
                method: "POST",
                body: formData
            });
            const data = await res.json();

            if (data.success) {
                const imgWebPath = `/media/images/${data.filename}`;
                t2iResult.innerHTML = `
                    <div class="generation-result-wrapper">
                        <img src="${imgWebPath}" alt="Generated T2I Result">
                        <div class="result-actions">
                            <a href="${imgWebPath}" download class="btn btn-secondary flex-1 text-center">다운로드</a>
                            <button class="btn btn-primary flex-1" onclick="document.querySelector('[data-tab=library]').click()">보관함에서 확인</button>
                        </div>
                    </div>
                `;
                log(`T2I 생성 완료: ${data.filename} (${data.mock ? 'Mock 모드' : '실제 API'})`, "success");
            } else {
                showResultError(t2iResult, data.error);
                log(`T2I 생성 실패: ${data.error}`, "error");
            }
        } catch (err) {
            showResultError(t2iResult, "네트워크 서버 에러가 발생했습니다.");
            log(`T2I 에러: ${err.message}`, "error");
        } finally {
            btnT2i.disabled = false;
            btnT2i.innerHTML = `<span>이미지 생성하기</span>`;
        }
    });

    // 2. Image to Image (I2I)
    const i2iForm = document.getElementById("i2i-form");
    const i2iResult = document.getElementById("i2i-result");
    const btnI2i = document.getElementById("btn-generate-i2i");

    i2iForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const prompt = document.getElementById("i2i-prompt").value.trim();
        const fileInput = document.getElementById("i2i-file");

        if (!fileInput.files.length) {
            alert("원본 이미지를 업로드해 주세요.");
            return;
        }

        btnI2i.disabled = true;
        btnI2i.innerHTML = `<div class="spinner" style="width:16px;height:16px;border-width:2px;margin:0;"></div> <span>편집 중...</span>`;
        i2iResult.innerHTML = `
            <div class="loader-container">
                <div class="spinner"></div>
                <p>xAI Imagine 모델이 이미지를 재해석하여 편집 중입니다...</p>
            </div>
        `;
        log(`I2I 편집 시작: "${prompt}"`);

        try {
            const formData = new FormData(i2iForm);
            const res = await fetch("/api/i2i", {
                method: "POST",
                body: formData
            });
            const data = await res.json();

            if (data.success) {
                const imgWebPath = `/media/edits/${data.filename}`;
                i2iResult.innerHTML = `
                    <div class="generation-result-wrapper">
                        <img src="${imgWebPath}" alt="Generated I2I Result">
                        <div class="result-actions">
                            <a href="${imgWebPath}" download class="btn btn-secondary flex-1 text-center">다운로드</a>
                            <button class="btn btn-primary flex-1" onclick="document.querySelector('[data-tab=library]').click()">보관함에서 확인</button>
                        </div>
                    </div>
                `;
                log(`I2I 편집 완료: ${data.filename} (${data.mock ? 'Mock 모드' : '실제 API'})`, "success");
            } else {
                showResultError(i2iResult, data.error);
                log(`I2I 편집 실패: ${data.error}`, "error");
            }
        } catch (err) {
            showResultError(i2iResult, "네트워크 에러가 발생했습니다.");
            log(`I2I 에러: ${err.message}`, "error");
        } finally {
            btnI2i.disabled = false;
            btnI2i.innerHTML = `<span>편집본 생성하기</span>`;
        }
    });

    // 3. Image to Video (I2V) & Polling Flow
    const i2vForm = document.getElementById("i2v-form");
    const i2vResult = document.getElementById("i2v-result");
    const btnI2v = document.getElementById("btn-generate-i2v");

    i2vForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const prompt = document.getElementById("i2v-prompt").value.trim();
        const fileInput = document.getElementById("i2v-file");

        if (!fileInput.files.length) {
            alert("첫 프레임 이미지를 업로드해 주세요.");
            return;
        }

        btnI2v.disabled = true;
        btnI2v.innerHTML = `<div class="spinner" style="width:16px;height:16px;border-width:2px;margin:0;"></div> <span>작업 등록 중...</span>`;
        i2vResult.innerHTML = `
            <div class="loader-container">
                <div class="spinner"></div>
                <p>동영상 애니메이션 작업을 대기열에 등록하는 중...</p>
            </div>
        `;
        log(`I2V 비동기 작업 등록 시도: "${prompt}"`);

        try {
            const formData = new FormData(i2vForm);
            const res = await fetch("/api/i2v", {
                method: "POST",
                body: formData
            });
            const data = await res.json();

            if (data.success) {
                activeVideoJobId = data.job_id;
                log(`I2V 작업 등록 성공: ID = ${activeVideoJobId}. 상태 모니터링 폴링 시작.`, "info");
                startVideoPolling();
            } else {
                showResultError(i2vResult, data.error);
                log(`I2V 등록 실패: ${data.error}`, "error");
                btnI2v.disabled = false;
                btnI2v.innerHTML = `<span>비디오 생성하기</span>`;
            }
        } catch (err) {
            showResultError(i2vResult, "네트워크 오류가 발생했습니다.");
            log(`I2V 에러: ${err.message}`, "error");
            btnI2v.disabled = false;
            btnI2v.innerHTML = `<span>비디오 생성하기</span>`;
        }
    });

    function startVideoPolling() {
        if (videoPollInterval) clearInterval(videoPollInterval);
        
        // Show initial progress bar
        i2vResult.innerHTML = `
            <div class="loader-container">
                <div class="spinner"></div>
                <p id="video-progress-text">비디오 작업을 준비하고 있습니다 (0%)...</p>
                <div class="progress-container">
                    <div class="progress-bar" id="video-progress-bar" style="width: 5%"></div>
                </div>
            </div>
        `;

        videoPollInterval = setInterval(async () => {
            if (!activeVideoJobId) {
                clearInterval(videoPollInterval);
                return;
            }

            try {
                const res = await fetch(`/api/jobs/${activeVideoJobId}`);
                const job = await res.json();

                if (job.status === "failed") {
                    clearInterval(videoPollInterval);
                    showResultError(i2vResult, job.error || "영상 생성이 대기열 도중 실패했습니다.");
                    log(`I2V 작업 실패: ${job.error}`, "error");
                    btnI2v.disabled = false;
                    btnI2v.innerHTML = `<span>비디오 생성하기</span>`;
                } else if (job.status === "completed") {
                    clearInterval(videoPollInterval);
                    const videoWebPath = `/media/videos/${job.result_filename}`;
                    i2vResult.innerHTML = `
                        <div class="generation-result-wrapper">
                            <video src="${videoWebPath}" controls autoplay loop></video>
                            <div class="result-actions">
                                <a href="${videoWebPath}" download class="btn btn-secondary flex-1 text-center">다운로드</a>
                                <button class="btn btn-primary flex-1" onclick="document.querySelector('[data-tab=library]').click()">보관함에서 확인</button>
                            </div>
                        </div>
                    `;
                    log(`I2V 동영상 완성: ${job.result_filename} (${job.mock_mode ? 'Mock 모드' : '실제 API'})`, "success");
                    btnI2v.disabled = false;
                    btnI2v.innerHTML = `<span>비디오 생성하기</span>`;
                } else {
                    // Update progress UI
                    const progressText = document.getElementById("video-progress-text");
                    const progressBar = document.getElementById("video-progress-bar");
                    
                    let statusLabel = "대기열 작업 중";
                    if (job.status === "processing") statusLabel = "xAI 가 영상 렌더링 중";
                    if (job.status === "downloading") statusLabel = "미디어를 로컬로 저장 중";
                    
                    if (progressText && progressBar) {
                        progressText.innerText = `${statusLabel} (${job.progress}%)...`;
                        progressBar.style.width = `${job.progress}%`;
                    }
                    
                    log(`I2V 작업 폴링: ${job.status} (${job.progress}%)`);
                }
            } catch (err) {
                log(`I2V 폴링 통신 장애: ${err.message}`, "warning");
            }
        }, 3000);
    }

    // 4. Reverse Prompt (Vision)
    const visionForm = document.getElementById("vision-form");
    const visionResult = document.getElementById("vision-result");
    const btnVision = document.getElementById("btn-generate-vision");

    visionForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const fileInput = document.getElementById("vision-file");

        if (!fileInput.files.length) {
            alert("분석할 이미지를 업로드해 주세요.");
            return;
        }

        btnVision.disabled = true;
        btnVision.innerHTML = `<div class="spinner" style="width:16px;height:16px;border-width:2px;margin:0;"></div> <span>그림 읽는 중...</span>`;
        visionResult.innerHTML = `
            <div class="loader-container">
                <div class="spinner"></div>
                <p>xAI Vision 멀티모달 모델이 그림의 세부 요소를 묘사하고 있습니다...</p>
            </div>
        `;
        log(`Vision 분석 시작: ${fileInput.files[0].name}`);

        try {
            const formData = new FormData(visionForm);
            const res = await fetch("/api/reverse-prompt", {
                method: "POST",
                body: formData
            });
            const data = await res.json();

            if (data.success) {
                // Renders analysis details with routing options
                visionResult.innerHTML = `
                    <div class="prompt-extracted-box">
                        <h4>이미지 묘사 설명 (Description)</h4>
                        <div class="extracted-description">${data.description}</div>
                        
                        <h4>생성용 추출 프롬프트 (Prompt)</h4>
                        <div class="extracted-prompt" id="extracted-prompt-text">${data.generation_prompt}</div>
                        
                        <div class="prompt-actions-grid">
                            <button class="btn btn-secondary" id="btn-copy-extracted">📋 복사하기</button>
                            <button class="btn btn-primary" id="btn-export-t2i">T2I 전송</button>
                            <button class="btn btn-primary" id="btn-export-i2i" style="background:var(--purple-gradient);box-shadow:none;">I2I 전송</button>
                            <button class="btn btn-primary" id="btn-export-i2v" style="background:var(--purple-gradient);box-shadow:none;">I2V 전송</button>
                        </div>
                    </div>
                `;
                
                // Add event listeners to copy and export buttons
                document.getElementById("btn-copy-extracted").addEventListener("click", () => {
                    navigator.clipboard.writeText(data.generation_prompt);
                    alert("프롬프트가 클립보드에 복사되었습니다!");
                    log("클립보드에 추출 프롬프트가 복사되었습니다.");
                });

                document.getElementById("btn-export-t2i").addEventListener("click", () => {
                    document.getElementById("t2i-prompt").value = data.generation_prompt;
                    switchTab("t2i");
                    log("프롬프트를 T2I 입력창으로 전송했습니다.");
                });

                document.getElementById("btn-export-i2i").addEventListener("click", () => {
                    document.getElementById("i2i-prompt").value = data.generation_prompt;
                    switchTab("i2i");
                    log("프롬프트를 I2I 입력창으로 전송했습니다.");
                });

                document.getElementById("btn-export-i2v").addEventListener("click", () => {
                    document.getElementById("i2v-prompt").value = data.generation_prompt;
                    switchTab("i2v");
                    log("프롬프트를 I2V 입력창으로 전송했습니다.");
                });

                log("Vision 이미지 분석 완료 및 프롬프트 추출 성공", "success");
            } else {
                showResultError(visionResult, data.error);
                log(`Vision 분석 실패: ${data.error}`, "error");
            }
        } catch (err) {
            showResultError(visionResult, "네트워크 에러가 발생했습니다.");
            log(`Vision 에러: ${err.message}`, "error");
        } finally {
            btnVision.disabled = false;
            btnVision.innerHTML = `<span>이미지 분석 시작</span>`;
        }
    });

    // Helper: Render errors in results
    function showResultError(container, message) {
        container.innerHTML = `
            <div class="alert alert-error" style="margin:20px; max-width:85%;">
                <span class="alert-icon">⚠️</span>
                <span class="alert-message">요청을 완료할 수 없습니다: ${message}</span>
            </div>
        `;
    }

    // --- LIBRARY & GALLERY ---
    const galleryGrid = document.getElementById("library-gallery");
    const filterButtons = document.querySelectorAll(".filter-btn");

    filterButtons.forEach(btn => {
        btn.addEventListener("click", () => {
            filterButtons.forEach(b => b.classList.remove("active"));
            btn.classList.add("active");
            
            const filter = btn.getAttribute("data-filter");
            renderGallery(filter);
        });
    });

    async function loadLibrary() {
        galleryGrid.innerHTML = `
            <div class="gallery-empty">
                <div class="spinner" style="margin:0 auto 16px;"></div>
                <p>미디어 라이브러리 목록을 읽는 중...</p>
            </div>
        `;
        
        try {
            const res = await fetch("/api/library");
            libraryData = await res.json();
            
            // Get active filter
            const activeFilter = document.querySelector(".filter-btn.active").getAttribute("data-filter");
            renderGallery(activeFilter);
        } catch (err) {
            galleryGrid.innerHTML = `
                <div class="gallery-empty">
                    <p style="color:var(--danger-color)">라이브러리 로드 오류: ${err.message}</p>
                </div>
            `;
            log(`라이브러리 로드 에러: ${err.message}`, "error");
        }
    }

    function renderGallery(filter = "all") {
        if (!libraryData || libraryData.length === 0) {
            galleryGrid.innerHTML = `
                <div class="gallery-empty">
                    <p>저장된 이미지나 비디오가 없습니다. 스튜디오 탭에서 결과물을 생성해 보세요!</p>
                </div>
            `;
            return;
        }

        // Filter data
        const filtered = libraryData.filter(item => {
            if (filter === "all") return true;
            return item.type === filter;
        });

        if (filtered.length === 0) {
            galleryGrid.innerHTML = `
                <div class="gallery-empty">
                    <p>선택하신 카테고리의 결과물이 존재하지 않습니다.</p>
                </div>
            `;
            return;
        }

        galleryGrid.innerHTML = "";
        
        filtered.forEach(item => {
            const card = document.createElement("div");
            card.className = "lib-card";
            
            let badgeClass = "badge-image";
            let typeLabel = "IMAGE";
            if (item.type === "edit") {
                badgeClass = "badge-edit";
                typeLabel = "EDIT";
            } else if (item.type === "video") {
                badgeClass = "badge-video";
                typeLabel = "VIDEO";
            }
            
            // Generate content preview
            let mediaPreview = "";
            if (item.type === "video") {
                mediaPreview = `
                    <div class="video-overlay-play">▶</div>
                    <img src="/static/images/video_placeholder.png" alt="Video Thumbnail" onerror="this.src='https://images.unsplash.com/photo-1618005182384-a83a8bd57fbe?w=400'">
                `;
            } else {
                mediaPreview = `<img src="${item.web_path}" alt="Thumbnail">`;
            }

            card.innerHTML = `
                <div class="lib-thumb-container">
                    <span class="lib-badge ${badgeClass}">${typeLabel}</span>
                    ${mediaPreview}
                </div>
                <div class="lib-info">
                    <p class="lib-prompt-snippet">${item.prompt}</p>
                    <div class="lib-meta-row">
                        <span>${item.resolution}</span>
                        <span>${item.timestamp.split(" ")[0]}</span>
                    </div>
                </div>
            `;
            
            card.addEventListener("click", () => {
                openMediaModal(item);
            });
            
            galleryGrid.appendChild(card);
        });
    }

    // Modal Details Panel
    function openMediaModal(item) {
        modalPrompt.innerText = item.prompt;
        modalDate.innerText = item.timestamp;
        modalModel.innerText = item.model;
        modalResolution.innerText = item.resolution;
        
        // Format size
        const kb = Math.round(item.size_bytes / 1024);
        modalSize.innerText = kb > 1024 ? `${(kb / 1024).toFixed(1)} MB` : `${kb} KB`;
        
        // Set type badge
        modalTypeBadge.innerText = item.type.toUpperCase();
        modalTypeBadge.className = "modal-badge";
        if (item.type === "image") modalTypeBadge.classList.add("badge-image");
        if (item.type === "edit") modalTypeBadge.classList.add("badge-edit");
        if (item.type === "video") modalTypeBadge.classList.add("badge-video");

        // Set media tag
        if (item.type === "video") {
            modalMediaView.innerHTML = `<video src="${item.web_path}" controls autoplay loop></video>`;
        } else {
            modalMediaView.innerHTML = `<img src="${item.web_path}" alt="Full View">`;
        }

        // Set download link
        btnModalDownload.href = item.web_path;
        btnModalDownload.setAttribute("download", item.web_path.split("/").pop());

        // Copy and reuse handler
        btnModalReusePrompt.onclick = () => {
            navigator.clipboard.writeText(item.prompt);
            
            // Switch to appropriate tab based on type and seed inputs
            if (item.type === "video") {
                document.getElementById("i2v-prompt").value = item.prompt;
                switchTab("i2v");
            } else if (item.type === "edit") {
                document.getElementById("i2i-prompt").value = item.prompt;
                switchTab("i2i");
            } else {
                document.getElementById("t2i-prompt").value = item.prompt;
                switchTab("t2i");
            }
            
            closeMediaModal();
            log(`라이브러리에서 프롬프트를 복사하여 '${item.type}' 탭으로 보냈습니다.`);
        };

        galleryModal.classList.add("active");
    }

    function closeMediaModal() {
        galleryModal.classList.remove("active");
        modalMediaView.innerHTML = ""; // Stop playing video
    }

    closeModal.addEventListener("click", closeMediaModal);
    
    // Close modal on background click
    galleryModal.addEventListener("click", (e) => {
        if (e.target === galleryModal) {
            closeMediaModal();
        }
    });

    // --- SETTINGS CONTROLS ---

    // Toggle mock mode
    mockModeToggle.addEventListener("change", async () => {
        const checked = mockModeToggle.checked;
        log(`Toggling mock mode request: ${checked}`);

        try {
            const res = await fetch("/api/settings/toggle-mode", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ mock_mode: checked })
            });
            const data = await res.json();
            
            if (data.forced) {
                mockModeToggle.checked = true;
                alert("Mock 토큰으로 로그인되어 실시간 모드로 전환할 수 없습니다.");
                log("실시간 모드 전환 불가: 가상 토큰 로그인 상태", "warning");
            } else {
                // Update badge and class
                if (data.mock_mode) {
                    modeBadge.innerText = "Mock 모드 작동 중";
                    modeBadge.className = "mode-badge mock-active";
                    log("Mock 모드가 활성화되었습니다. 모든 생성물이 가상 파일로 대체됩니다.", "warning");
                } else {
                    modeBadge.innerText = "xAI API 연동 중";
                    modeBadge.className = "mode-badge live-active";
                    log("Live API 모드가 활성화되었습니다. 실제 과금이 유발될 수 있습니다.", "success");
                }
            }
            fetchDiagnostics();
        } catch (err) {
            log(`모드 변경 요청 실패: ${err.message}`, "error");
        }
    });

    // Update keys
    updateKeyForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const keyVal = settingsTokenInput.value.trim();
        if (!keyVal) {
            alert("갱신할 키 또는 토큰 값을 입력해 주세요.");
            return;
        }

        log("토큰 갱신 시도 중...");
        try {
            const res = await fetch("/api/settings/update-key", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ xai_token: keyVal })
            });
            const data = await res.json();

            if (data.success) {
                settingsTokenInput.value = "";
                alert("토큰이 정상 갱신되었습니다!");
                log("토큰이 갱신되었습니다.", "success");
                
                // Toggle mode status dynamically
                if (data.mock_mode) {
                    mockModeToggle.checked = true;
                    modeBadge.innerText = "Mock 모드 작동 중";
                    modeBadge.className = "mode-badge mock-active";
                } else {
                    mockModeToggle.checked = false;
                    modeBadge.innerText = "xAI API 연동 중";
                    modeBadge.className = "mode-badge live-active";
                }
                
                fetchDiagnostics();
            } else {
                alert(`토큰 검증 실패: ${data.error}`);
                log(`토큰 갱신 실패: ${data.error}`, "error");
            }
        } catch (err) {
            log(`토큰 통신 중 에러: ${err.message}`, "error");
        }
    });

    // Fetch Diagnostics
    async function fetchDiagnostics() {
        try {
            const res = await fetch("/health");
            const health = await res.json();

            diagApiStatus.innerText = health.status === "healthy" ? "연결 양호" : "점검 필요";
            diagApiStatus.style.color = health.status === "healthy" ? "var(--success-color)" : "var(--danger-color)";
            
            diagTokenState.innerText = health.xai_token_state;
            
            log(`진단 데이터 갱신 완료: 서버 상태 = ${health.status}`);
        } catch (err) {
            diagApiStatus.innerText = "연결 끊김";
            diagApiStatus.style.color = "var(--danger-color)";
            log("서버 진단 실패 (서버 오프라인)", "error");
        }
    }

    // --- INITIALIZATION ---
    fetchDiagnostics();
    // Pre-create images folder placeholder inside JS to avoid image layout break
    const placeholder = document.createElement("img");
    placeholder.src = "/static/images/video_placeholder.png";
    placeholder.onload = () => {};
    placeholder.onerror = () => {
        // Automatically make a tiny SVG placeholder if the png is not loaded yet
        // In the next commands we will write a static blank png placeholder so we don't have broken images.
    };
});
