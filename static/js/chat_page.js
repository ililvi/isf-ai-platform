const chatForm = document.getElementById('chatForm');
const messageInput = document.getElementById('messageInput');
const messages = document.getElementById('messages');
const modelSelect = document.getElementById('modelSelect');
const selectedModel = document.getElementById('selectedModel');
const newChatButton = document.getElementById('newChatButton');
const attachButton = document.getElementById('attachButton');
const sendButton = document.getElementById('sendButton');
const historyList = document.getElementById('historyList');
const fileInput = document.getElementById('fileInput');
const filePreviewContainer = document.getElementById('filePreviewContainer');
const fileNameDisplay = document.getElementById('fileNameDisplay');
const filePreviewVisual = document.getElementById('filePreviewVisual');
const filePreviewMeta = document.getElementById('filePreviewMeta');
const imageGenerationButton = document.getElementById('imageGenerationButton');
const imageGenerationHint = document.getElementById('imageGenerationHint');
const removeFileBtn = document.getElementById('removeFileBtn');
const syncStatus = document.getElementById('syncStatus');
const selectionReferenceContainer = document.getElementById('selectionReferenceContainer');
const selectionReferenceTextElement = document.getElementById('selectionReferenceText');
const selectionReferenceMetaElement = document.getElementById('selectionReferenceMeta');
const clearSelectionReferenceButton = document.getElementById('clearSelectionReferenceButton');
const projectList = document.getElementById('projectList');
const currentProjectElement = document.getElementById('currentProject');
const appShell = document.querySelector('.app');
const sidebarElement = document.getElementById('appSidebar');
const sidebarToggleButton = document.getElementById('sidebarToggleButton');
const sidebarBackdrop = document.getElementById('sidebarBackdrop');
const sidebarMobileQuery = window.matchMedia('(max-width: 760px)');

let projects = [];
let chatThreads = [];
let selectedProjectId = null;
let currentChatProjectId = null;

let selectedFile = null;
let selectedFilePreviewUrl = null;
let imageGenerationMode = false;
const DEFAULT_MESSAGE_PLACEHOLDER = '무엇이든 물어보세요';
const MAX_ATTACHMENT_SIZE = 10 * 1024 * 1024;
let isSending = false;
let currentThreadId = null;
let currentMessages = [];
let currentServerVersion = 0;
let currentRevision = 0;
let currentUserKey = 'anonymous';
let syncTimer = null;
let cacheDbPromise = null;
let syncInFlight = null;
let speechAvailable = false;
let imageGenerationAvailable = false;
let selectionAskMenu = null;
let selectionAskMenuButton = null;
let selectionAskTimer = null;
let selectedTextForAsk = '';
let selectedReferenceText = '';

document.addEventListener('DOMContentLoaded', async () => {
    setSidebarCollapsed(
        localStorage.getItem('isf-sidebar-collapsed') === 'true'
    );
    sidebarToggleButton?.addEventListener('click', () => {
        setSidebarCollapsed(!appShell.classList.contains('sidebar-collapsed'));
    });
    sidebarBackdrop?.addEventListener('click', () => setSidebarCollapsed(true));
    sidebarMobileQuery.addEventListener('change', (event) => {
        setSidebarCollapsed(event.matches);
    });
    document.addEventListener('keydown', (event) => {
        if (event.key === 'Escape' && sidebarMobileQuery.matches) {
            setSidebarCollapsed(true);
        }
    });

    await checkAuthStatus();
    await loadChatHistory();
    if (sessionStorage.getItem('isf_sidebar_mode') !== 'group') {
        await restoreActiveConversation();
    }
    setupProfileMenu();
    setupSelectionAskMenu();
    clearSelectionReferenceButton?.addEventListener('click', clearSelectionReference);

    if (newChatButton) {
        newChatButton.addEventListener('click', startNewChat);
    }

    if (chatForm) {
        chatForm.addEventListener('submit', handleSendMessage);
    }

    if (messageInput) {
        messageInput.addEventListener('keydown', (event) => {
            if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
                event.preventDefault();
                chatForm.requestSubmit();
            }
        });

        messageInput.addEventListener('input', () => {
            messageInput.style.height = 'auto';
            messageInput.style.height = `${Math.min(messageInput.scrollHeight, 180)}px`;
            updateSendButton();
        });
    }

    if (modelSelect) {
        modelSelect.addEventListener('change', updateSelectedModelText);
    }

    if (attachButton && fileInput) {
        attachButton.addEventListener('click', () => {
            fileInput.click();
        });

        fileInput.addEventListener('change', (event) => {
            const file = event.target.files?.[0];

            if (!file) return;

            if (file.size > MAX_ATTACHMENT_SIZE) {
                clearSelectedFile();
                setSyncStatus('첨부파일은 10MB 이하만 올릴 수 있습니다.');
                return;
            }

            selectedFile = file;
            if (imageGenerationMode) setImageGenerationMode(false);
            renderSelectedFilePreview(file);
            updateSendButton();
        });
    }

    if (removeFileBtn) {
        removeFileBtn.addEventListener('click', clearSelectedFile);
    }

    if (imageGenerationButton) {
        imageGenerationButton.addEventListener('click', () => {
            if (selectedFile) {
                setSyncStatus('이미지 생성 모드를 사용하려면 먼저 첨부파일을 제거해 주세요.');
                return;
            }
            setImageGenerationMode(!imageGenerationMode);
        });
    }

    updateSelectedModelText();
    updateSendButton();

    window.addEventListener('online', () => flushConversation());
    document.addEventListener('visibilitychange', () => {
        if (document.visibilityState === 'hidden') flushConversation();
    });
    window.addEventListener('pagehide', persistAndBeacon);
});

function setSidebarCollapsed(collapsed) {
    if (!appShell || !sidebarElement) return;

    appShell.classList.toggle('sidebar-collapsed', collapsed);
    sidebarElement.setAttribute('aria-hidden', 'false');
    sidebarElement.classList.toggle('is-collapsed', collapsed);
    localStorage.setItem('isf-sidebar-collapsed', String(collapsed));
    sidebarToggleButton?.setAttribute('aria-expanded', String(!collapsed));
    sidebarToggleButton?.setAttribute(
        'aria-label',
        collapsed ? '사이드바 열기' : '사이드바 닫기'
    );

    if (sidebarBackdrop) {
        sidebarBackdrop.hidden = collapsed || !sidebarMobileQuery.matches;
    }
}

function setupProfileMenu() {
    const button = document.getElementById('profileMenuBtn');
    const dropdown = document.getElementById('profileDropdown');

    if (!button || !dropdown) {
        console.error('프로필 메뉴 요소를 찾을 수 없습니다.');
        return;
    }

    dropdown.hidden = true;
    button.setAttribute('aria-expanded', 'false');

    button.addEventListener('click', (event) => {
        event.stopPropagation();

        const shouldOpen = dropdown.hidden;

        dropdown.hidden = !shouldOpen;
        button.setAttribute('aria-expanded', String(shouldOpen));
    });

    document.addEventListener('click', (event) => {
        if (!event.target.closest('.profile')) {
            closeProfileMenu();
        }
    });

    document.addEventListener('keydown', (event) => {
        if (event.key === 'Escape') {
            closeProfileMenu();
        }
    });

    dropdown.addEventListener('click', (event) => {
        const logoutButton = event.target.closest('#logoutButton');

        if (logoutButton) {
            handleLogout(event);
        }
    });
}

function closeProfileMenu() {
    const button = document.getElementById('profileMenuBtn');
    const dropdown = document.getElementById('profileDropdown');

    if (dropdown) {
        dropdown.hidden = true;
    }

    if (button) {
        button.setAttribute('aria-expanded', 'false');
    }
}

async function checkAuthStatus() {
    const usernameElement = document.getElementById('profileUsername');
    const emailElement = document.getElementById('profileEmail');
    const avatarElement = document.getElementById('profileAvatar');
    const dropdown = document.getElementById('profileDropdown');

    try {
        const response = await fetch('/api/me', {
            credentials: 'same-origin'
        });

        if (!response.ok) {
            throw new Error(`사용자 정보 조회 실패: ${response.status}`);
        }

        const data = await response.json();

        if (data.isLoggedIn) {
            const username = data.username || '사용자';
            const email = data.email || '';
            currentUserKey = String(data.id || email || 'logged-in-user');
            try {
                const toolResponse = await fetch('/api/tools/status', { credentials: 'same-origin' });
                if (toolResponse.ok) {
                    const toolStatus = await toolResponse.json();
                    speechAvailable = Boolean(toolStatus.speech_stt_tts);
                    imageGenerationAvailable = Boolean(toolStatus.image_generation);
                    if (imageGenerationButton) {
                        imageGenerationButton.disabled = !imageGenerationAvailable;
                        imageGenerationButton.title = imageGenerationAvailable
                            ? '이미지 만들기'
                            : '이미지 생성을 사용하려면 OPENAI_API_KEY 또는 GEMINI_API_KEY 설정이 필요합니다.';
                    }
                }
            } catch (error) {
                console.warn('도구 상태 조회 실패:', error);
            }

            if (usernameElement) {
                usernameElement.textContent = `${username} 님`;
            }

            if (emailElement) {
                emailElement.textContent = email;
            }

            if (avatarElement) {
                avatarElement.textContent = username.charAt(0);
            }

            if (dropdown) {
                dropdown.innerHTML = `
                    <a href="/profile.html" class="profile-dropdown-item">
                        <svg viewBox="0 0 24 24"
                             fill="none"
                             stroke="currentColor"
                             stroke-width="1.8"
                             stroke-linecap="round"
                             stroke-linejoin="round"
                             aria-hidden="true">
                            <circle cx="12" cy="8" r="4"/>
                            <path d="M5 21v-2a7 7 0 0 1 14 0v2"/>
                        </svg>
                        <span>내 정보 및 설정</span>
                    </a>

                    <div class="profile-dropdown-divider"></div>

                    <button type="button"
                            class="profile-dropdown-item logout-item"
                            id="logoutButton">
                        <svg viewBox="0 0 24 24"
                             fill="none"
                             stroke="currentColor"
                             stroke-width="1.8"
                             stroke-linecap="round"
                             stroke-linejoin="round"
                             aria-hidden="true">
                            <path d="M10 17l5-5-5-5"/>
                            <path d="M15 12H3"/>
                            <path d="M12 3h6a3 3 0 0 1 3 3v12a3 3 0 0 1-3 3h-6"/>
                        </svg>
                        <span>로그아웃</span>
                    </button>
                `;
            }
        } else {
            if (usernameElement) {
                usernameElement.textContent = '게스트';
            }

            if (emailElement) {
                emailElement.textContent = '로그인 또는 회원가입';
            }

            if (avatarElement) {
                avatarElement.textContent = 'ISF';
            }

            if (dropdown) {
                dropdown.innerHTML = `
                    <a href="/login.html" class="profile-dropdown-item">
                        로그인
                    </a>
                    <div class="profile-dropdown-divider"></div>
                    <a href="/signup.html" class="profile-dropdown-item">
                        회원가입
                    </a>
                `;
            }
        }
    } catch (error) {
        console.error('인증 상태 확인 오류:', error);

        if (usernameElement) {
            usernameElement.textContent = '사용자';
        }

        if (emailElement) {
            emailElement.textContent = '계정 정보를 확인할 수 없습니다';
        }
    }
}

async function handleLogout(event) {
    if (event) {
        event.preventDefault();
    }

    try {
        await flushConversation();
        const response = await fetch('/api/logout', {
            method: 'POST',
            credentials: 'same-origin'
        });

        if (!response.ok) {
            throw new Error(`로그아웃 실패: ${response.status}`);
        }

        window.location.href = '/login.html';
    } catch (error) {
        console.error('로그아웃 오류:', error);
        alert('로그아웃 중 오류가 발생했습니다.');
    }
}

async function loadProjects() {
    if (!projectList) return;

    try {
        const response = await fetch('/api/projects', {
            credentials: 'same-origin'
        });

        if (!response.ok) {
            throw new Error(`프로젝트 조회 실패: ${response.status}`);
        }

        const data = await response.json();
        projects = Array.isArray(data.projects) ? data.projects : [];
        renderProjects();
        updateCurrentProject();
    } catch (error) {
        console.error('프로젝트 조회 오류:', error);
        projectList.textContent = '프로젝트를 불러오지 못했습니다.';
    }
}


let projectsExpanded = false;

function renderProjects() {
    if (!projectList) return;

    projectList.innerHTML = '';

    const allButton = document.createElement('button');
    allButton.type = 'button';
    allButton.className = 'history-item project-all-item';
    allButton.textContent = '전체 대화';
    allButton.classList.toggle('active', selectedProjectId === null);
    allButton.addEventListener('click', () => selectProject(null));
    projectList.appendChild(allButton);

    const visibleProjects = projectsExpanded
        ? projects
        : projects.slice(0, 4);

    visibleProjects.forEach((project) => {
        const item = document.createElement('div');
        item.className = 'history-item project-folder-item';

        const title = document.createElement('span');
        title.className = 'history-title';
        title.textContent = project.name;
        title.addEventListener('click', () => {
            selectProject(Number(project.id));
        });

        const menu = document.createElement('button');
        menu.type = 'button';
        menu.className = 'history-delete-btn';
        menu.textContent = '⋯';
        menu.title = '프로젝트 관리';
        menu.setAttribute('aria-label', '프로젝트 관리');
        menu.addEventListener('click', (event) => {
            event.stopPropagation();
            showProjectMenu(event.currentTarget, project);
        });

        item.classList.toggle(
            'active',
            selectedProjectId === Number(project.id)
        );

        item.append(title, menu);
        projectList.appendChild(item);
    });

    if (projects.length > 4) {
        const moreButton = document.createElement('button');
        moreButton.type = 'button';
        moreButton.className = 'project-more-button';

        moreButton.setAttribute(
            'aria-expanded',
            String(projectsExpanded)
        );

        moreButton.innerHTML = `
            <svg viewBox="0 0 24 24" fill="none"
                 stroke="currentColor" stroke-width="1.8"
                 stroke-linecap="round" stroke-linejoin="round">
                <path d="${projectsExpanded
                    ? 'm6 15 6-6 6 6'
                    : 'm6 9 6 6 6-6'}"/>
            </svg>
            <span>${projectsExpanded
                ? '\uC811\uAE30'
                : '\uB354 \uBCF4\uAE30 (' + (projects.length - 4) + ')'}</span>
        `;

        moreButton.addEventListener('click', () => {
            projectsExpanded = !projectsExpanded;
            renderProjects();
        });

        projectList.appendChild(moreButton);
    }
}

function selectProject(projectId) {
    if (isSending) return;
    selectedProjectId = projectId;
    renderProjects();
    renderChatHistory();
}

function updateCurrentProject() {
    if (!currentProjectElement) return;

    const projectId = chatThreads.find(
        (thread) => Number(thread.id) === Number(currentThreadId)
    )?.project_id ?? currentChatProjectId;

    const project = projects.find(
        (item) => Number(item.id) === Number(projectId)
    );

    currentProjectElement.textContent =
        projectId != null && project
            ? project.name
            : '미분류';
}

async function loadChatHistory() {
    if (!historyList) return;

    try {
        const response = await fetch('/api/chats', {
            credentials: 'same-origin'
        });

        if (!response.ok) {
            throw new Error(`대화 조회 실패: ${response.status}`);
        }

        const data = await response.json();
        chatThreads = Array.isArray(data.threads) ? data.threads : [];

        await loadProjects();
        renderChatHistory();
    } catch (error) {
        console.error('대화 목록 조회 오류:', error);
        historyList.textContent = '대화 목록을 불러오지 못했습니다.';
    }
}



function renderChatHistory() {
    if (!historyList) return;

    let pinnedSection = document.getElementById('pinnedThreadsSection');

    if (!pinnedSection) {
        pinnedSection = document.createElement('section');
        pinnedSection.id = 'pinnedThreadsSection';
        pinnedSection.className = 'sidebar-section';

        const heading = document.createElement('p');
        heading.className = 'sidebar-title';
        heading.textContent = '\uACE0\uC815\uB41C \uC2A4\uB808\uB4DC';

        const pinnedList = document.createElement('div');
        pinnedList.id = 'pinnedThreadsList';

        pinnedSection.append(heading, pinnedList);

        const historySection = historyList.closest('.history-section');
        if (historySection) {
            historySection.parentNode.insertBefore(
                pinnedSection, historySection
            );
        }
    }

    const pinnedList = document.getElementById('pinnedThreadsList');
    const pinnedIds = getPinnedChats().map(Number);

    historyList.replaceChildren();
    pinnedList.replaceChildren();

    const filtered = chatThreads.filter(thread =>
        selectedProjectId === null ||
        Number(thread.project_id) === Number(selectedProjectId)
    );

    const pinned = filtered.filter(thread =>
        pinnedIds.includes(Number(thread.id))
    );

    const recent = filtered.filter(thread =>
        !pinnedIds.includes(Number(thread.id))
    );

    pinnedSection.hidden = pinned.length === 0;

    function addThread(container, thread) {
        const item = document.createElement('div');
        item.className = 'history-item';
        item.dataset.conversationId = thread.id;

        const title = document.createElement('span');
        title.className = 'history-title';
        title.textContent = thread.title;

        title.addEventListener('click', () => {
            if (!isSending) loadChatThread(thread.id);
        });

        const menu = document.createElement('button');
        menu.type = 'button';
        menu.className = 'history-delete-btn';
        menu.textContent = '\u22EF';
        menu.title = '\uB300\uD654 \uAD00\uB9AC';
        menu.setAttribute('aria-label', menu.title);

        menu.addEventListener('click', event => {
            event.stopPropagation();
            showChatMenu(menu, thread);
        });

        item.append(title, menu);
        container.appendChild(item);
    }

    pinned.forEach(thread => addThread(pinnedList, thread));
    recent.forEach(thread => addThread(historyList, thread));

    if (!recent.length) {
        const empty = document.createElement('p');
        empty.className = 'empty-message';
        empty.textContent = '\uCD5C\uADFC \uB300\uD654\uAC00 \uC5C6\uC2B5\uB2C8\uB2E4.';
        historyList.appendChild(empty);
    }

    setActiveHistoryItem();

    document.querySelectorAll(
        '#pinnedThreadsList .history-item'
    ).forEach(item => {
        item.classList.toggle(
            'active',
            currentThreadId !== null &&
            Number(item.dataset.conversationId) === Number(currentThreadId)
        );
    });
}

async function deleteChatThread(threadId) {
    try {
        const response = await fetch(`/api/chats/${threadId}`, {
            method: 'DELETE'
        });

        const data = await response.json();

        if (response.ok) {
            await deleteCachedConversation(threadId);
            if (currentThreadId === threadId) {
                currentThreadId = null;
                currentMessages = [];
                currentServerVersion = 0;
                currentRevision = 0;
                setActiveConversationKey();
                createWelcomeScreen();
            }

            await loadChatHistory();
        } else {
            alert(data.message || '대화를 삭제하지 못했습니다.');
        }
    } catch (error) {
        console.error('대화 삭제 오류:', error);
        alert('대화 삭제 중 오류가 발생했습니다.');
    }
}

async function loadChatThread(threadId) {
    if (isSending || !messages) return;
    window.closeGroupChatView?.();

    try {
        await flushConversation();
        const response = await fetch(`/api/chats/${threadId}`);
        const data = await response.json();

        if (!response.ok) {
            alert(data.message || '대화를 불러오지 못했습니다.');
            return;
        }

        currentThreadId = threadId;
        currentServerVersion = data.version || 0;
        currentMessages = Array.isArray(data.messages) ? data.messages : [];
        currentRevision = 0;

        const cached = await readCachedConversation(threadId);
        if (cached?.dirty && cached.messages?.length >= currentMessages.length) {
            currentMessages = cached.messages;
            currentServerVersion = cached.serverVersion ?? currentServerVersion;
            currentRevision = cached.revision || 0;
        } else {
            await persistCurrentConversation(false);
        }
        setActiveConversationKey();
        messages.innerHTML = '';

        if (currentMessages.length > 0) {
            renderSavedMessages();
        } else {
            createWelcomeScreen();
        }

        setActiveHistoryItem();
        if (cached?.dirty) scheduleConversationSync(1000);

        if (messageInput) {
            messageInput.focus();
        }
    } catch (error) {
        console.error('대화 세부 내용 로드 실패:', error);
    }
}

async function startNewChat() {
    if (isSending) return;
    window.closeGroupChatView?.();

    await flushConversation();
    currentThreadId = null;
    currentMessages = [];
    currentServerVersion = 0;
    currentRevision = 0;
    setActiveConversationKey();
    createWelcomeScreen();
    clearSelectedFile();
    clearSelectionReference();

    if (messageInput) {
        messageInput.value = '';
        messageInput.style.height = '34px';
        messageInput.focus();
    }

    setActiveHistoryItem();
    updateSendButton();
}


function setActiveHistoryItem() {
    const historyItems = document.querySelectorAll('.history-item');

    historyItems.forEach((item) => {
        const itemId = Number(item.dataset.conversationId);

        item.classList.toggle(
            'active',
            itemId === Number(currentThreadId) && currentThreadId !== null
        );
    });

    const thread = chatThreads.find(
        (item) => Number(item.id) === Number(currentThreadId)
    );

    const projectId = currentThreadId === null
        ? null
        : thread?.project_id ?? currentChatProjectId;

    const project = projects.find(
        (item) => Number(item.id) === Number(projectId)
    );

    if (currentProjectElement) {
        currentProjectElement.textContent = project
            ? project.name
            : '미분류';
    }
}

async function consumeChatEventStream(response, onDelta, onMeta, onImageEvent) {
    const contentType = response.headers.get('content-type') || '';
    if (!contentType.includes('text/event-stream')) {
        let payload = {};
        try {
            payload = await response.json();
        } catch (_) {
            // Keep the fallback message below for non-JSON proxy errors.
        }
        throw new Error(payload.message || payload.error || '스트리밍 응답을 시작하지 못했습니다.');
    }

    if (!response.body) {
        throw new Error('브라우저가 스트리밍 응답을 지원하지 않습니다.');
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder('utf-8');
    let buffer = '';
    let finalPayload = null;
    let streamError = null;
    let streamMeta = null;

    const processFrame = (frame) => {
        const data = frame
            .split(/\r?\n/)
            .filter((line) => line.startsWith('data:'))
            .map((line) => line.slice(5).trimStart())
            .join('\n');
        if (!data) return;

        let payload;
        try {
            payload = JSON.parse(data);
        } catch (error) {
            console.warn('잘못된 스트리밍 이벤트를 무시했습니다.', error);
            return;
        }

        if (payload.type === 'meta') {
            streamMeta = payload;
            if (typeof onMeta === 'function') onMeta(payload);
        } else if (payload.type === 'delta') {
            if (payload.text) onDelta(String(payload.text), payload.provider);
        } else if (payload.type === 'image_status' || payload.type === 'image_preview') {
            if (typeof onImageEvent === 'function') onImageEvent(payload);
        } else if (payload.type === 'done') {
            finalPayload = payload;
        } else if (payload.type === 'error') {
            streamError = new Error(payload.message || 'AI 응답 생성에 실패했습니다.');
            streamError.streamMeta = streamMeta;
        }
    };

    let terminalEventReceived = false;
    try {
        while (true) {
            const { value, done } = await reader.read();
            if (done) break;
            buffer += decoder.decode(value, { stream: true });
            buffer = buffer.replace(/\r\n/g, '\n');

            let boundary;
            while ((boundary = buffer.indexOf('\n\n')) !== -1) {
                const frame = buffer.slice(0, boundary);
                buffer = buffer.slice(boundary + 2);
                processFrame(frame);
                // The server's `done` event is the authoritative end of the
                // AI turn. Do not keep the composer locked while waiting for
                // the HTTP stream/socket to close separately.
                if (streamError || finalPayload) {
                    terminalEventReceived = true;
                    break;
                }
            }
            if (terminalEventReceived) break;
        }

        if (terminalEventReceived) {
            try {
                await reader.cancel();
            } catch (_) {
                // The stream may already have been closed by the server.
            }
        } else {
            buffer += decoder.decode();
            if (buffer.trim()) processFrame(buffer);
        }
    } finally {
        reader.releaseLock();
    }

    if (streamError) throw streamError;
    if (!finalPayload) {
        const error = new Error('AI 스트리밍 연결이 예기치 않게 종료되었습니다. 다시 시도해 주세요.');
        error.streamMeta = streamMeta;
        throw error;
    }
    return finalPayload;
}

function createStreamingAssistantMessage(provider = '') {
    if (!messages) return null;
    const article = document.createElement('article');
    article.className = 'message assistant streaming-message';
    if (provider) article.dataset.provider = normalizeAiProvider(provider);

    const content = document.createElement('div');
    content.className = 'message-content';

    const text = document.createElement('span');
    text.className = 'message-text';

    const cursor = document.createElement('span');
    cursor.className = 'streaming-cursor';
    cursor.setAttribute('aria-hidden', 'true');
    cursor.textContent = '▍';

    content.append(text, cursor);
    article.appendChild(content);
    messages.appendChild(article);
    messages.scrollTop = messages.scrollHeight;
    return { article, text, cursor };
}

async function handleSendMessage(event) {
    if (event) {
        event.preventDefault();
    }

    if (window.isGroupChatActive?.()) {
        if (!messageInput || isSending) return;
        const draftText = messageInput.value.trim();
        const referenceText = selectedReferenceText;
        const text = buildMessageWithSelectionReference(draftText, referenceText);
        const attachment = selectedFile;
        if (!text && !attachment) return;
        const imageGenerationRequest = imageGenerationMode;
        if (imageGenerationRequest && attachment) {
            setSyncStatus('이미지 생성 모드에서는 첨부파일 없이 설명을 입력해 주세요.');
            return;
        }

        isSending = true;
        updateSendButton();
        try {
            await window.sendGroupChatMessage({
                message: text,
                model: modelSelect?.value || 'gpt',
                models: imageGenerationRequest
                    ? [modelSelect?.value || 'gpt']
                    : [...selectedProviders],
                attachment,
                imageGeneration: imageGenerationRequest,
            });
            messageInput.value = '';
            messageInput.style.height = '34px';
            clearSelectedFile();
            clearSelectionReference();
            if (imageGenerationRequest) setImageGenerationMode(false);
        } catch (error) {
            setSyncStatus(error.message || '그룹 메시지를 보내지 못했습니다.');
        } finally {
            isSending = false;
            updateSendButton();
            messageInput.focus();
        }
        return;
    }

    if (!messageInput || !messages || isSending) return;

    const draftText = messageInput.value.trim();
    const referenceText = selectedReferenceText;
    const text = buildMessageWithSelectionReference(draftText, referenceText);

    if (!text && !selectedFile) return;

    const provider = modelSelect ? modelSelect.value : 'gpt';
    const attachment = selectedFile;
    const imageGenerationRequest = imageGenerationMode;
    const providers = imageGenerationRequest
        ? [provider]
        : [...selectedProviders];
    const comparisonMode = providers.length > 1;
    const comparisonStreams = new Map();
    let comparisonGrid = null;
    if (imageGenerationRequest && attachment) {
        setSyncStatus('이미지 생성 모드에서는 첨부파일 없이 설명을 입력해 주세요.');
        return;
    }

    isSending = true;
    updateSendButton();

    let thinkingIndicator = null;
    let userMessageElement = null;
    let streamingMessage = null;
    let streamedThreadId = null;
    let streamedReply = '';

    try {
        let fileData = null;

        if (attachment) {
            fileData = await convertFileToBase64(attachment);
        }

        const fileToSend = attachment
            ? {
                name: attachment.name,
                mime_type: getFileMimeType(attachment),
                data: fileData
            }
            : null;

        const displayMessage = attachment && !isImageFile(attachment)
            ? `[첨부파일: ${attachment.name}]\n${text}`
            : text;

        const priorHistory = currentMessages.filter(item => item.comparison_selected !== false);
        let localAttachmentUrl = null;
        if (attachment) localAttachmentUrl = URL.createObjectURL(attachment);
        currentMessages.push({
            id: createMessageId(),
            role: 'user',
            content: displayMessage,
            ...(attachment ? { attachment_name: attachment.name } : {}),
            provider,
            created_at: new Date().toISOString(),
        });
        userMessageElement = addMessage(
            'user',
            displayMessage,
            '',
            [],
            attachment ? {
                name: attachment.name,
                mime_type: getFileMimeType(attachment),
                size: attachment.size,
                local_url: localAttachmentUrl,
            } : null
        );
        currentRevision += 1;
        await persistCurrentConversation(true);

        messageInput.value = '';
        messageInput.style.height = '34px';
        clearSelectedFile();
        clearSelectionReference();
        if (imageGenerationRequest) setImageGenerationMode(false);

        thinkingIndicator = imageGenerationRequest
            ? addImageGenerationIndicator(provider)
            : addThinkingIndicator();

        const response = await fetch('/api/chat/send', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'Accept': 'text/event-stream'
            },
            credentials: 'same-origin',
            body: JSON.stringify({
                thread_id: currentThreadId,
                message: text,
                model: provider,
                models: providers,
                file: fileToSend,
                image_generation: imageGenerationRequest,
                stream: true,
                history: [...priorHistory, currentMessages[currentMessages.length - 1]].slice(-21),
            })
        });

        if (!response.ok) {
            let errorData = {};
            try {
                errorData = await response.json();
            } catch (_) {
                // The server may return a plain-text error for gateway failures.
            }
            const failedUserMessage = currentMessages[currentMessages.length - 1];
            if (errorData.attachment && failedUserMessage?.role === 'user') {
                failedUserMessage.attachment = errorData.attachment;
                replaceMessageAttachment(userMessageElement, errorData.attachment);
            }
            if (errorData.thread_id && currentThreadId === null) {
                currentThreadId = Number(errorData.thread_id);
                currentServerVersion = errorData.document_version || 0;
                await deleteCachedConversation(null);
                setActiveConversationKey();
                setActiveHistoryItem();
                await persistCurrentConversation(true);
            }
            throw new Error(
                errorData.message || errorData.error || 'API 요청에 실패했습니다.'
            );
        }

        const data = await consumeChatEventStream(
            response,
            (piece, responseProvider) => {
                if (comparisonMode) {
                    removeThinkingIndicator(thinkingIndicator);
                    thinkingIndicator = null;

                    if (!comparisonGrid) {
                        comparisonGrid = document.createElement('div');
                        comparisonGrid.className = 'comparison-grid';
                        comparisonGrid.style.setProperty('--model-count', providers.length);
                        messages.appendChild(comparisonGrid);

                        providers.forEach(name => {
                            const card = document.createElement('article');
                            card.className = 'comparison-card';

                            const heading = document.createElement('strong');
                            heading.className = 'comparison-heading';
                            heading.textContent = name.toUpperCase();

                            const body = document.createElement('div');
                            body.className = 'message-text';
                            body.dataset.provider = normalizeAiProvider(name);
                            body.textContent = '답변 생성 중...';

                            card.append(heading, body);
                            comparisonGrid.appendChild(card);

                            comparisonStreams.set(name, {
                                card,
                                body,
                                reply: ''
                            });
                        });
                    }

                    const stream = comparisonStreams.get(responseProvider);
                    if (stream) {
                        stream.reply += piece;
                        renderMessageText(stream.body, stream.reply, 'assistant');
                    }

                    messages.scrollTop = messages.scrollHeight;
                    return;
                }
                if (!streamingMessage) {
                    removeThinkingIndicator(thinkingIndicator);
                    thinkingIndicator = null;
                    streamingMessage = createStreamingAssistantMessage(provider);
                }
                if (!streamingMessage) return;
                streamedReply += piece;
                renderMessageText(streamingMessage.text, streamedReply, 'assistant');
                messages.scrollTop = messages.scrollHeight;
            },
            (meta) => {
                streamedThreadId = meta.thread_id || meta.conversation_id || null;
            },
            (imageEvent) => {
                updateImageGenerationIndicator(thinkingIndicator, imageEvent);
            }
        );

        const previousThreadId = currentThreadId;
        currentThreadId = data.thread_id;
        if (previousThreadId === null) {
            await deleteCachedConversation(null);
            currentRevision = 0;
        }
        currentServerVersion = data.document_version || currentServerVersion;

        removeThinkingIndicator(thinkingIndicator);
        thinkingIndicator = null;
        if (streamingMessage?.article?.isConnected) {
            streamingMessage.article.remove();
        }
        streamingMessage = null;

        const sentUserMessage = currentMessages[currentMessages.length - 1];

        if (comparisonMode && Array.isArray(data.results)) {
            comparisonGrid?.remove();

            const grid = document.createElement('div');
            grid.className = 'comparison-grid';
            grid.style.setProperty('--model-count', providers.length);
            messages.appendChild(grid);

            providers.forEach(name => {
                const result = data.results.find(item => item.provider === name);

                const card = document.createElement('article');
                card.className = 'comparison-card';
                card.dataset.provider = normalizeAiProvider(name);

                const heading = document.createElement('strong');
                heading.className = 'comparison-heading';
                heading.textContent = name.toUpperCase();

                const body = document.createElement('div');
                body.className = 'message-text';
                body.dataset.provider = normalizeAiProvider(name);

                card.append(heading, body);
                grid.appendChild(card);

                if (!result || result.type === 'model_error') {
                    body.textContent = result?.message || '응답 생성 실패';
                    return;
                }

                renderMessageText(body, result.reply || '', 'assistant');

                const selectButton = document.createElement('button');
                selectButton.type = 'button';
                selectButton.className = 'comparison-select-button';
                selectButton.textContent = '이 답변으로 계속하기';

                selectButton.addEventListener('click', () => {
                    selectComparisonAnswer(grid, card, name, sentUserMessage.id);
                });

                card.appendChild(selectButton);

                currentMessages.push({
                    id: createMessageId(),
                    role: 'assistant',
                    content: result.reply || '',
                    comparison_group_id: sentUserMessage.id,
                    comparison_selected: null,
                    provider: name,
                    model: result.model || '',
                    incomplete: Boolean(result.incomplete),
                    ...(result.assets?.length ? { assets: result.assets } : {}),
                    created_at: new Date().toISOString()
                });
            });
        } else {

        const generatedAssets = Array.isArray(data.assets) ? data.assets : [];
        const assistantProvider = imageGenerationRequest && generatedAssets[0]?.provider
            ? generatedAssets[0].provider
            : (data.provider || provider);
        addMessage(
            'assistant',
            stripGeneratedAssetLinks(data.reply, generatedAssets),
            assistantProvider,
            generatedAssets,
            null,
            Boolean(data.incomplete)
        );

        currentMessages.push({
            id: createMessageId(),
            role: 'assistant',
            content: generatedAssets.length
                ? generatedAssets.map((asset) => asset.title).join(' · ')
                : data.reply,
            ...(generatedAssets.length ? { assets: generatedAssets } : {}),
            provider: assistantProvider,
            model: data.model || '',
            incomplete: Boolean(data.incomplete),
            created_at: new Date().toISOString(),
        });

        }

        if (data.attachment_name) sentUserMessage.attachment_name = data.attachment_name;
        if (data.attachment_text) sentUserMessage.attachment_text = data.attachment_text;
        if (data.attachment) {
            sentUserMessage.attachment = data.attachment;
            replaceMessageAttachment(userMessageElement, data.attachment);
        }
        currentRevision += 1;

        // The AI turn is complete at this point. Start local persistence, but
        // release the composer before ancillary work (usage accounting and
        // sidebar refresh) so a slow background request cannot block the next
        // user message.
        const persistCompletedTurn = persistCurrentConversation(true);
        scheduleConversationSync();
        releaseSendLock();
        await persistCompletedTurn;

        if (Number.isInteger(data.used_tokens) && data.used_tokens > 0) {
            try {
                const usageResponse = await fetch('/api/session/usage', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    credentials: 'same-origin',
                    body: JSON.stringify({ used_tokens: data.used_tokens })
                });
                if (!usageResponse.ok) {
                    console.warn('토큰 사용량 저장 실패:', usageResponse.status);
                }
            } catch (usageError) {
                console.warn('토큰 사용량 저장 실패:', usageError);
            }
        }

        void loadChatHistory();
    } catch (error) {
        // Unlock immediately on failure as well. Error recovery and history
        // synchronization must not leave the send button disabled.
        releaseSendLock();
        comparisonGrid?.remove();
        console.error('채팅 전송 오류:', error);

        if (currentThreadId === null && (streamedThreadId || error.streamMeta?.thread_id)) {
            currentThreadId = Number(streamedThreadId || error.streamMeta.thread_id);
            await deleteCachedConversation(null);
            setActiveConversationKey();
            setActiveHistoryItem();
        }
        if (error.streamMeta?.attachment) {
            const failedUserMessage = currentMessages[currentMessages.length - 1];
            if (failedUserMessage?.role === 'user') {
                failedUserMessage.attachment = error.streamMeta.attachment;
                replaceMessageAttachment(userMessageElement, error.streamMeta.attachment);
            }
        }

        if (streamingMessage?.article?.isConnected) {
            streamingMessage.article.remove();
        }
        streamingMessage = null;

        // A failed provider call must not discard the user's buffered turn.
        // For an existing chat, or a new chat whose server ID was returned on
        // failure, persist the full JSONB snapshot immediately.
        if (currentThreadId !== null && currentMessages.length) {
            await persistCurrentConversation(true);
            await flushConversation();
            await loadChatHistory();
        }

        removeThinkingIndicator(thinkingIndicator);

        addMessage(
            'assistant',
            error.message || '응답을 불러오지 못했습니다.',
            '오류'
        );
    } finally {
        removeThinkingIndicator(thinkingIndicator);
        // Fallback release for every early-return/error path. This is
        // idempotent because success and catch paths may release earlier.
        releaseSendLock();

        if (messageInput) {
            messageInput.focus();
        }
    }
}

function normalizeAiProvider(provider) {
    const value = String(provider || '').trim().toLowerCase();
    if (value.includes('claude')) return 'claude';
    if (value.includes('gemini')) return 'gemini';
    if (value.includes('gpt') || value.includes('openai')) return 'gpt';
    return value;
}

function getAiProviderLabel(provider) {
    return ({
        gpt: 'GPT',
        claude: 'Claude',
        gemini: 'Gemini'
    })[normalizeAiProvider(provider)] || String(provider || 'AI').toUpperCase();
}

function setupSelectionAskMenu() {
    if (selectionAskMenu || !document.body) return;

    selectionAskMenu = document.createElement('div');
    selectionAskMenu.className = 'selection-ask-menu';
    selectionAskMenu.hidden = true;
    selectionAskMenu.setAttribute('role', 'toolbar');
    selectionAskMenu.setAttribute('aria-label', '선택한 문구로 AI에게 질문');

    selectionAskMenuButton = document.createElement('button');
    selectionAskMenuButton.type = 'button';
    selectionAskMenuButton.className = 'selection-ask-menu-button';
    selectionAskMenuButton.addEventListener('mousedown', event => event.preventDefault());
    selectionAskMenuButton.addEventListener('click', askSelectedTextToProvider);
    selectionAskMenu.appendChild(selectionAskMenuButton);
    document.body.appendChild(selectionAskMenu);

    const scheduleUpdate = () => {
        window.clearTimeout(selectionAskTimer);
        selectionAskTimer = window.setTimeout(updateSelectionAskMenu, 90);
    };

    document.addEventListener('selectionchange', scheduleUpdate);
    document.addEventListener('pointerup', event => {
        if (selectionAskMenu?.contains(event.target)) return;
        scheduleUpdate();
    });
    document.addEventListener('keyup', event => {
        if (['Shift', 'ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', 'Home', 'End'].includes(event.key)) {
            scheduleUpdate();
        }
    });
    document.addEventListener('pointerdown', event => {
        if (!selectionAskMenu?.contains(event.target)) hideSelectionAskMenu();
    });
    document.addEventListener('contextmenu', () => {
        window.setTimeout(updateSelectionAskMenu, 90);
    });
    window.addEventListener('resize', hideSelectionAskMenu);
    window.addEventListener('scroll', hideSelectionAskMenu, true);
}

function getSelectionElement(node) {
    if (!node) return null;
    const element = node.nodeType === Node.ELEMENT_NODE ? node : node.parentElement;
    return element?.closest?.('.message-text') || null;
}

function updateSelectionAskMenu() {
    if (!selectionAskMenu || isSending) {
        hideSelectionAskMenu();
        return;
    }

    const selection = window.getSelection();
    if (!selection || selection.isCollapsed || !selection.rangeCount) {
        hideSelectionAskMenu();
        return;
    }

    const selectedText = selection.toString().trim();
    if (!selectedText) {
        hideSelectionAskMenu();
        return;
    }

    const range = selection.getRangeAt(0);
    const startContainer = getSelectionElement(range.startContainer);
    const endContainer = getSelectionElement(range.endContainer);
    if (!startContainer || startContainer !== endContainer) {
        hideSelectionAskMenu();
        return;
    }

    const comparisonCard = startContainer.closest('.comparison-card');
    const assistantMessage = startContainer.closest('.message.assistant');
    const provider = normalizeAiProvider(
        comparisonCard?.dataset.provider ||
        startContainer.dataset.provider ||
        assistantMessage?.dataset.provider
    );

    if (!['gpt', 'claude', 'gemini'].includes(provider)) {
        hideSelectionAskMenu();
        return;
    }

    const selectionRect = range.getBoundingClientRect();
    if (!selectionRect || (!selectionRect.width && !selectionRect.height)) {
        hideSelectionAskMenu();
        return;
    }

    // The source provider is used only to verify that the selection came
    // from an AI answer. The follow-up is sent to the currently selected
    // provider set, which may be one model or all three models.
    selectedTextForAsk = selectedText;
    selectionAskMenuButton.textContent = 'AI에게 물어보기';
    selectionAskMenu.hidden = false;
    selectionAskMenu.style.left = '0px';
    selectionAskMenu.style.top = '0px';

    requestAnimationFrame(() => {
        if (!selectionAskMenu || selectionAskMenu.hidden) return;
        const menuRect = selectionAskMenu.getBoundingClientRect();
        const margin = 12;
        const left = Math.max(
            margin,
            Math.min(
                selectionRect.left + selectionRect.width / 2 - menuRect.width / 2,
                window.innerWidth - menuRect.width - margin
            )
        );
        let top = selectionRect.top - menuRect.height - 10;
        if (top < margin) {
            top = Math.min(
                window.innerHeight - menuRect.height - margin,
                selectionRect.bottom + 10
            );
        }
        selectionAskMenu.style.left = `${left}px`;
        selectionAskMenu.style.top = `${Math.max(margin, top)}px`;
    });
}

function hideSelectionAskMenu() {
    if (selectionAskMenu) selectionAskMenu.hidden = true;
}

function setSelectionReference(text) {
    selectedReferenceText = String(text || '').trim();
    if (!selectionReferenceContainer || !selectionReferenceTextElement) return;

    // Show a readable preview of exactly what will be attached to the next prompt.
    // Long selections remain fully accessible through the scrollable preview.
    selectionReferenceTextElement.textContent = selectedReferenceText;
    selectionReferenceTextElement.title = selectedReferenceText;
    if (selectionReferenceMetaElement) {
        const characterCount = Array.from(selectedReferenceText).length;
        selectionReferenceMetaElement.textContent = `${characterCount.toLocaleString('ko-KR')}자`;
    }
    selectionReferenceContainer.hidden = !selectedReferenceText;
    updateSendButton();
}

function clearSelectionReference() {
    selectedReferenceText = '';
    if (selectionReferenceTextElement) {
        selectionReferenceTextElement.textContent = '';
        selectionReferenceTextElement.removeAttribute('title');
    }
    if (selectionReferenceMetaElement) selectionReferenceMetaElement.textContent = '';
    if (selectionReferenceContainer) selectionReferenceContainer.hidden = true;
    updateSendButton();
}

function buildMessageWithSelectionReference(draftText, referenceText) {
    const draft = String(draftText || '').trim();
    const reference = String(referenceText || '').trim();
    if (!reference) return draft;

    const quotedText = reference
        .split(/\r?\n/)
        .map(line => `> ${line}`)
        .join('\n');
    const question = draft || '선택한 문구의 의미와 맥락을 설명해 줘.';
    return `${question}\n\n[참고 문구]\n${quotedText}`;
}

function askSelectedTextToProvider() {
    const selectedText = selectedTextForAsk;
    hideSelectionAskMenu();

    if (!selectedText || isSending || !messageInput) return;

    // Add the highlighted text as a removable reference chip in the composer.
    // The user can write a question and explicitly send it afterwards.
    setSelectionReference(selectedText);
    window.getSelection?.()?.removeAllRanges();
    messageInput.focus();
    setSyncStatus('선택한 문구를 입력창에 첨부했습니다. 질문을 작성한 뒤 전송하세요.');
}

function renderMessageText(element, text, role) {
    if (role === 'assistant' && window.marked && window.DOMPurify) {
        element.innerHTML = DOMPurify.sanitize(
            marked.parse(text, { gfm: true, breaks: true })
        );
    } else {
        element.textContent = text;
    }
}

function addMessage(role, text, modelName = '', assets = [], attachment = null, incomplete = false) {
    if (!messages) return;

    removeWelcomeScreen();

    const message = document.createElement('article');
    message.className = `message ${role}`;
    if (role === 'assistant' && modelName && modelName !== '오류') {
        message.dataset.provider = normalizeAiProvider(modelName);
    }

    const messageContent = document.createElement('div');
    messageContent.className = 'message-content';

    let content = String(text ?? '');
    if (role === 'user' && isImageAttachment(attachment)) {
        content = content.replace(/^\[첨부파일:\s*[^\]]+\]\s*/, '').trim();
    }
    const imageRegex = /!\[.*?\]\((https?:\/\/.*?)\)/g;
    const imageMatches = [...content.matchAll(imageRegex)];

    if (imageMatches.length > 0) {
        const cleanText = content.replace(imageRegex, '').trim();

        if (cleanText) {
            const messageText = document.createElement('span');
            messageText.className = 'message-text';
            renderMessageText(messageText, cleanText, role);
            messageContent.appendChild(messageText);
        }

        imageMatches.forEach((match) => {
            const imgUrl = match[1];

            const imgContainer = document.createElement('div');
            imgContainer.className = 'image-loading-container';

            const loader = document.createElement('div');
            loader.className = 'image-spinner';
            loader.textContent = '🎨 AI가 이미지를 그리고 있습니다...';

            const img = document.createElement('img');
            img.alt = '생성된 이미지';
            img.style.display = 'none';

            img.onload = () => {
                loader.remove();
                img.style.display = 'block';
                imgContainer.style.border = 'none';
                imgContainer.style.minHeight = 'auto';
                messages.scrollTop = messages.scrollHeight;
            };

            img.onerror = () => {
                loader.textContent =
                    '⚠️ 이미지를 불러오지 못했습니다. 잠시 후 다시 시도해 주세요.';
            };

            imgContainer.appendChild(loader);
            imgContainer.appendChild(img);
            messageContent.appendChild(imgContainer);

            img.src = imgUrl;
        });
    } else if (content) {
        const messageText = document.createElement('span');
        messageText.className = 'message-text';
        renderMessageText(messageText, content, role);
        messageContent.appendChild(messageText);
    }

    appendMessageAttachment(messageContent, attachment);

    if (Array.isArray(assets)) {
        assets.forEach((asset) => appendGeneratedAsset(messageContent, asset));
    }

    if (role === 'assistant' && modelName) {
        const modelLabel = document.createElement('strong');
        modelLabel.className = 'model-label';
        modelLabel.textContent = String(modelName).toUpperCase();
        messageContent.appendChild(modelLabel);
    }


    if (role === 'assistant' && modelName !== '오류') {
        const actions = document.createElement('div');
        actions.className = 'message-actions';

        const icons = {
            copy: '<rect x="8" y="8" width="13" height="13" rx="2"/><path d="M16 8V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h3"/>',
            check: '<path d="M20 6 9 17l-5-5"/>',
            volume: '<path d="M11 5 6 9H3v6h3l5 4V5Z"/><path d="M15.5 8.5a5 5 0 0 1 0 7"/><path d="M19 5a10 10 0 0 1 0 14"/>',
            loading: '<path d="M12 2a10 10 0 1 0 10 10"/>'
        };

        const makeButton = (name, label) => {
            const button = document.createElement('button');
            button.type = 'button';
            button.className = 'message-action-button';
            button.title = label;
            button.setAttribute('aria-label', label);
            button.innerHTML = `<svg viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">${icons[name]}</svg>`;
            return button;
        };

        const copyButton = makeButton('copy', '답변 복사');

        copyButton.addEventListener('click', async () => {
            try {
                await navigator.clipboard.writeText(content);
                copyButton.innerHTML = makeButton('check', '복사됨').innerHTML;
                copyButton.title = '복사됨';

                setTimeout(() => {
                    copyButton.innerHTML = makeButton('copy', '답변 복사').innerHTML;
                    copyButton.title = '답변 복사';
                }, 2000);
            } catch (error) {
                alert('복사에 실패했습니다.');
            }
        });

        actions.appendChild(copyButton);

        if (speechAvailable) {
            const speechButton = makeButton('volume', 'AI 음성 듣기');

            speechButton.addEventListener('click', async () => {
                speechButton.disabled = true;
                speechButton.innerHTML = makeButton('loading', '음성 생성 중').innerHTML;
                speechButton.classList.add('is-loading');

                try {
                    const response = await fetch('/api/speech/synthesize', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        credentials: 'same-origin',
                        body: JSON.stringify({ text: content.slice(0, 4000) })
                    });

                    if (!response.ok) {
                        const error = await response.json();
                        throw new Error(error.message || '음성을 생성하지 못했습니다.');
                    }

                    const audio = document.createElement('audio');
                    audio.controls = true;
                    audio.setAttribute('aria-label', 'AI 생성 음성');
                    audio.src = URL.createObjectURL(await response.blob());
                    speechButton.replaceWith(audio);
                } catch (error) {
                    speechButton.disabled = false;
                    speechButton.classList.remove('is-loading');
                    speechButton.innerHTML = makeButton('volume', 'AI 음성 듣기').innerHTML;
                    alert(error.message);
                }
            });

            actions.appendChild(speechButton);
        }

        messageContent.appendChild(actions);

        if (incomplete) {
            const notice = document.createElement('div');
            notice.className = 'message-continuation';

            const label = document.createElement('span');
            label.textContent = '\uCD9C\uB825 \uD55C\uB3C4\uC5D0 \uB3C4\uB2EC\uD588\uC2B5\uB2C8\uB2E4.';

            const button = document.createElement('button');
            button.type = 'button';
            button.textContent = '\uACC4\uC18D \uC0DD\uC131';

            button.addEventListener('click', () => {
                if (isSending || !messageInput || !chatForm || !modelSelect) return;
                if (!Array.from(modelSelect.options).some(option => option.value === modelName)) return;

                if (messageInput.value.trim() || selectedFile) return;
                if (message !== messages.lastElementChild) return;

                modelSelect.value = modelName;
                updateSelectedModelText();
                messageInput.value = '\uC774\uC804 \uB0B4\uC6A9\uC744 \uBC18\uBCF5\uD558\uC9C0 \uB9D0\uACE0 \uB04A\uAE34 \uC9C0\uC810\uBD80\uD130 \uC774\uC5B4\uC11C \uB2F5\uBCC0\uD574 \uC8FC\uC138\uC694.';
                messageInput.dispatchEvent(new Event('input'));
                button.disabled = true;
                chatForm.requestSubmit();
            });

            notice.append(label, button);
            messageContent.appendChild(notice);
        }
    }
    message.appendChild(messageContent);
    messages.appendChild(message);

    messages.scrollTop = messages.scrollHeight;
    return message;
}

function isImageAttachment(attachment) {
    if (!attachment) return false;
    const mime = String(attachment.mime_type || '').toLowerCase();
    const name = String(attachment.name || attachment.title || '').toLowerCase();
    return mime.startsWith('image/') || /\.(png|jpe?g|gif|webp)$/i.test(name);
}

function attachmentSourceUrl(attachment) {
    if (!attachment) return '';
    if (attachment.url || attachment.local_url) return attachment.url || attachment.local_url;
    if (attachment.id) return `/api/media/${encodeURIComponent(attachment.id)}`;
    return '';
}

function appendMessageAttachment(container, attachment) {
    if (!attachment?.name) return;
    const sourceUrl = attachmentSourceUrl(attachment);
    const item = document.createElement('div');
    item.className = 'message-attachment';

    if (isImageAttachment(attachment)) {
        item.classList.add('image-attachment-card');
        if (sourceUrl) {
            const previewLink = document.createElement('a');
            previewLink.className = 'message-image-link';
            previewLink.href = sourceUrl;
            previewLink.target = '_blank';
            previewLink.rel = 'noopener noreferrer';
            previewLink.setAttribute('aria-label', `${attachment.name} 원본 이미지 열기`);

            const image = document.createElement('img');
            image.className = 'message-attachment-image';
            image.alt = attachment.name;
            image.loading = 'lazy';
            image.src = sourceUrl;
            previewLink.appendChild(image);
            item.appendChild(previewLink);

            const caption = document.createElement('a');
            caption.className = 'message-attachment-name';
            caption.href = sourceUrl;
            caption.download = attachment.name;
            caption.rel = 'noopener';
            caption.textContent = attachment.name;
            item.appendChild(caption);
        } else {
            const fallback = document.createElement('span');
            fallback.className = 'message-attachment-name';
            fallback.textContent = `${attachment.name} · 이미지를 불러올 수 없습니다.`;
            item.appendChild(fallback);
        }
        container.appendChild(item);
        return;
    }

    if (sourceUrl) {
        const link = document.createElement('a');
        link.href = sourceUrl;
        link.download = attachment.name;
        link.rel = 'noopener';
        link.textContent = `📎 ${attachment.name}`;
        item.appendChild(link);
    } else {
        const label = document.createElement('span');
        label.textContent = `📎 ${attachment.name}`;
        item.appendChild(label);
    }

    container.appendChild(item);
}

function replaceMessageAttachment(messageElement, attachment) {
    const content = messageElement?.querySelector('.message-content');
    if (!content) return;
    const oldAttachment = content.querySelector('.message-attachment');
    const oldImage = oldAttachment?.querySelector('img');
    const oldLink = oldAttachment?.querySelector('a');
    const oldBlobUrl = oldImage?.src.startsWith('blob:')
        ? oldImage.src
        : (oldLink?.href.startsWith('blob:') ? oldLink.href : null);
    if (oldBlobUrl) URL.revokeObjectURL(oldBlobUrl);
    oldAttachment?.remove();
    appendMessageAttachment(content, attachment);
}

function stripGeneratedAssetLinks(text, assets) {
    let result = String(text ?? '');
    (assets || []).forEach((asset) => {
        if (asset?.url) {
            const escapedUrl = asset.url.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
            result = result.replace(new RegExp(`!?\\[[^\\]]*\\]\\(${escapedUrl}\\)`, 'g'), '');
        }
    });
    return result.trim();
}

function appendGeneratedAsset(container, asset) {
    if (!asset?.url) return;
    if (String(asset.mime_type || '').startsWith('image/')) {
        appendMessageAttachment(container, {
            id: asset.id,
            name: asset.name || `${asset.title || '생성된 이미지'}${String(asset.mime_type).toLowerCase() === 'image/jpeg' ? '.jpg' : String(asset.mime_type).toLowerCase() === 'image/webp' ? '.webp' : '.png'}`,
            mime_type: asset.mime_type,
            url: asset.url,
        });
        return;
    }

    const fileCard = document.createElement('div');
    fileCard.className = 'generated-file-asset';
    const link = document.createElement('a');
    link.href = asset.url;
    link.download = asset.title || asset.name || '생성 파일';
    link.rel = 'noopener';
    link.textContent = `📄 ${asset.title || asset.name || '파일 다운로드'}`;
    fileCard.appendChild(link);
    container.appendChild(fileCard);
}

function addThinkingIndicator() {
    if (!messages) return null;

    removeWelcomeScreen();

    const oldIndicator = document.getElementById('thinkingMessage');

    if (oldIndicator) {
        oldIndicator.remove();
    }

    const message = document.createElement('article');
    message.className = 'message assistant thinking-message';
    message.id = 'thinkingMessage';

    const messageContent = document.createElement('div');
    messageContent.className = 'message-content';

    const thinkingBubble = document.createElement('div');
    thinkingBubble.className = 'thinking-bubble';

    const thinkingDots = document.createElement('span');
    thinkingDots.className = 'thinking-dots';

    for (let i = 0; i < 3; i++) {
        thinkingDots.appendChild(document.createElement('span'));
    }

    thinkingBubble.appendChild(thinkingDots);
    messageContent.appendChild(thinkingBubble);
    message.appendChild(messageContent);
    messages.appendChild(message);

    messages.scrollTop = messages.scrollHeight;

    return message;
}

function addImageGenerationIndicator(provider) {
    if (!messages) return null;

    removeWelcomeScreen();
    const oldIndicator = document.getElementById('thinkingMessage');
    if (oldIndicator) removeThinkingIndicator(oldIndicator);

    const article = document.createElement('article');
    article.className = 'message assistant thinking-message image-generation-message';
    article.id = 'thinkingMessage';

    const content = document.createElement('div');
    content.className = 'message-content';

    const card = document.createElement('section');
    card.className = 'image-generation-card';
    card.setAttribute('role', 'status');
    card.setAttribute('aria-live', 'polite');
    card.setAttribute('aria-label', 'AI 이미지 생성 진행 상태');

    const header = document.createElement('div');
    header.className = 'image-generation-header';

    const icon = document.createElement('span');
    icon.className = 'image-generation-icon';
    icon.setAttribute('aria-hidden', 'true');
    icon.textContent = '✦';

    const headingWrap = document.createElement('div');
    headingWrap.className = 'image-generation-heading';
    const heading = document.createElement('strong');
    heading.className = 'image-generation-title';
    heading.textContent = '이미지를 만들고 있어요';
    const providerLabel = document.createElement('span');
    providerLabel.className = 'image-generation-provider';
    providerLabel.textContent = ({
        gpt: 'GPT 이미지 생성',
        gemini: 'Gemini 이미지 생성',
        claude: 'Claude 실시간 벡터 드로잉',
    })[String(provider || '').toLowerCase()] || 'AI 이미지 생성';
    headingWrap.append(heading, providerLabel);
    header.append(icon, headingWrap);

    const visual = document.createElement('div');
    visual.className = `image-generation-visual ${provider === 'claude' ? 'is-live-drawing' : 'is-waiting'}`;

    const shimmer = document.createElement('div');
    shimmer.className = 'image-generation-placeholder';
    shimmer.innerHTML = `
        <span class="image-generation-orbit" aria-hidden="true"><i></i><i></i><i></i></span>
        <strong>${provider === 'claude' ? '그림의 첫 요소를 준비하고 있어요' : '이미지 생성 모델이 작업 중입니다'}</strong>
        <small>${provider === 'claude' ? '완성되는 SVG 도형부터 이 영역에 실시간으로 나타납니다.' : '완료율을 임의로 표시하지 않고, 실제 응답을 기다리는 동안 진행 상태를 안내합니다.'}</small>
    `;

    const preview = document.createElement('img');
    preview.className = 'image-generation-live-preview';
    preview.alt = 'Claude가 실시간으로 생성 중인 벡터 이미지 미리보기';
    preview.hidden = true;

    visual.append(shimmer, preview);

    const footer = document.createElement('div');
    footer.className = 'image-generation-footer';
    const statusWrap = document.createElement('div');
    statusWrap.className = 'image-generation-status-wrap';
    const status = document.createElement('strong');
    status.className = 'image-generation-status';
    status.textContent = provider === 'claude' ? '실시간 그림 생성 준비 중' : '이미지 생성 요청 준비 중';
    const detail = document.createElement('span');
    detail.className = 'image-generation-detail';
    detail.textContent = provider === 'claude'
        ? 'Claude가 그림의 벡터 요소를 작성하면 이곳에 순서대로 표시합니다.'
        : '모델 응답이 도착하면 완성된 이미지를 바로 표시합니다.';
    statusWrap.append(status, detail);

    const elapsed = document.createElement('span');
    elapsed.className = 'image-generation-elapsed';
    elapsed.textContent = '00:00';
    footer.append(statusWrap, elapsed);

    const track = document.createElement('div');
    track.className = 'image-generation-track';
    const movingBar = document.createElement('span');
    movingBar.className = 'image-generation-track-indicator';
    track.appendChild(movingBar);

    card.append(header, visual, footer, track);
    content.appendChild(card);
    article.appendChild(content);
    messages.appendChild(article);
    messages.scrollTop = messages.scrollHeight;

    article.dataset.startedAt = String(Date.now());
    article.imageGenerationTimer = window.setInterval(() => {
        if (!article.isConnected) {
            window.clearInterval(article.imageGenerationTimer);
            article.imageGenerationTimer = null;
            return;
        }
        const seconds = Math.max(0, Math.floor((Date.now() - Number(article.dataset.startedAt)) / 1000));
        const minutesText = String(Math.floor(seconds / 60)).padStart(2, '0');
        const secondsText = String(seconds % 60).padStart(2, '0');
        elapsed.textContent = `${minutesText}:${secondsText} 경과`;
    }, 1000);

    return article;
}

function updateImageGenerationIndicator(indicator, event) {
    if (!indicator?.isConnected || !event) return;

    if (event.type === 'image_status') {
        const status = indicator.querySelector('.image-generation-status');
        const detail = indicator.querySelector('.image-generation-detail');
        const track = indicator.querySelector('.image-generation-track');
        const stageLabels = {
            connecting: '생성 요청 전달 중',
            generating: '이미지 생성 중',
            streaming: '실시간 그림 생성 중',
            saving: '완성된 이미지 저장 중',
        };
        if (status) status.textContent = stageLabels[event.stage] || '이미지 생성 중';
        if (detail && event.detail) detail.textContent = String(event.detail);
        if (track) track.classList.toggle('is-saving', event.stage === 'saving');
        return;
    }

    if (event.type === 'image_preview' && event.format === 'svg-base64' && event.data) {
        const preview = indicator.querySelector('.image-generation-live-preview');
        const placeholder = indicator.querySelector('.image-generation-placeholder');
        const visual = indicator.querySelector('.image-generation-visual');
        if (!preview) return;
        preview.src = `data:image/svg+xml;base64,${event.data}`;
        preview.hidden = false;
        placeholder?.classList.add('is-replaced');
        if (visual) visual.classList.add('has-live-preview');
        const status = indicator.querySelector('.image-generation-status');
        const detail = indicator.querySelector('.image-generation-detail');
        if (status) status.textContent = 'Claude가 그림을 실시간으로 그리고 있어요';
        if (detail) detail.textContent = '완성된 벡터 도형을 받아 현재 미리보기에 차례대로 반영하고 있습니다.';
        messages.scrollTop = messages.scrollHeight;
    }
}

function removeThinkingIndicator(indicator) {
    if (indicator) {
        if (indicator.imageGenerationTimer) {
            window.clearInterval(indicator.imageGenerationTimer);
            indicator.imageGenerationTimer = null;
        }
        if (indicator.isConnected) indicator.remove();
    }
}

function removeWelcomeScreen() {
    const welcome = document.getElementById('welcome');

    if (welcome) {
        welcome.remove();
    }
}

function createWelcomeScreen() {
    if (!messages) return;

    messages.innerHTML = `
        <div class="welcome" id="welcome">
            <div class="welcome-logo">ISF</div>
            <h1>무엇을 도와드릴까요?</h1>
            <p>사용할 AI 모델을 선택하고 질문을 입력해 주세요.</p>
        </div>
    `;
}

function releaseSendLock() {
    if (isSending) {
        isSending = false;
    }
    updateSendButton();
}

function updateSendButton() {
    if (!messageInput || !sendButton) return;

    const isEmpty = messageInput.value.trim() === '' && !selectedFile && !selectedReferenceText;

    sendButton.disabled = isEmpty || isSending;
    sendButton.setAttribute('aria-disabled', String(sendButton.disabled));
}

function updateSelectedModelText() {
    if (!selectedModel || !modelSelect) return;

    const option = modelSelect.options[modelSelect.selectedIndex];

    if (option) {
        selectedModel.textContent = `${option.text} 사용 중`;
    }
}

function getFileMimeType(file) {
    if (!file) return 'application/octet-stream';
    const browserType = String(file.type || '').split(';', 1)[0].toLowerCase();
    if (browserType && browserType !== 'application/octet-stream') return browserType;
    const extension = String(file.name || '').split('.').pop().toLowerCase();
    const knownTypes = {
        png: 'image/png', jpg: 'image/jpeg', jpeg: 'image/jpeg', gif: 'image/gif',
        webp: 'image/webp',
        pdf: 'application/pdf', txt: 'text/plain', csv: 'text/csv', json: 'application/json',
        md: 'text/markdown', docx: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        xlsx: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        pptx: 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
        hwp: 'application/x-hwp', hwpx: 'application/vnd.hancom.hwpx',
    };
    return knownTypes[extension] || 'application/octet-stream';
}

function isImageFile(file) {
    return Boolean(file && getFileMimeType(file).startsWith('image/'));
}

function renderSelectedFilePreview(file) {
    if (!filePreviewContainer) return;
    if (selectedFilePreviewUrl) {
        URL.revokeObjectURL(selectedFilePreviewUrl);
        selectedFilePreviewUrl = null;
    }
    filePreviewVisual?.replaceChildren();
    filePreviewContainer.classList.toggle('has-image', isImageFile(file));

    if (fileNameDisplay) {
        fileNameDisplay.textContent = isImageFile(file) ? file.name : `📎 ${file.name}`;
    }
    if (filePreviewMeta) {
        filePreviewMeta.textContent = `${(file.size / 1024).toFixed(0)} KB`;
    }

    if (isImageFile(file) && filePreviewVisual) {
        selectedFilePreviewUrl = URL.createObjectURL(file);
        const image = document.createElement('img');
        image.className = 'composer-image-thumb';
        image.alt = `${file.name} 미리보기`;
        image.src = selectedFilePreviewUrl;
        filePreviewVisual.appendChild(image);
        filePreviewVisual.hidden = false;
    } else if (filePreviewVisual) {
        filePreviewVisual.hidden = true;
    }

    filePreviewContainer.style.display = 'flex';
}

function setImageGenerationMode(enabled) {
    imageGenerationMode = Boolean(enabled);
    if (imageGenerationButton) {
        imageGenerationButton.classList.toggle('active', imageGenerationMode);
        imageGenerationButton.setAttribute('aria-pressed', String(imageGenerationMode));
    }
    if (imageGenerationHint) imageGenerationHint.hidden = !imageGenerationMode;
    if (messageInput) {
        messageInput.placeholder = imageGenerationMode
            ? '어떤 이미지를 만들까요? 원하는 장면과 스타일을 설명해 주세요.'
            : DEFAULT_MESSAGE_PLACEHOLDER;
    }
    updateSendButton();
    if (imageGenerationMode && messageInput) messageInput.focus();
}

function clearSelectedFile() {
    selectedFile = null;
    if (selectedFilePreviewUrl) {
        URL.revokeObjectURL(selectedFilePreviewUrl);
        selectedFilePreviewUrl = null;
    }
    if (fileInput) fileInput.value = '';
    if (filePreviewContainer) {
        filePreviewContainer.style.display = 'none';
        filePreviewContainer.classList.remove('has-image');
    }
    if (fileNameDisplay) fileNameDisplay.textContent = '';
    if (filePreviewMeta) filePreviewMeta.textContent = '';
    if (filePreviewVisual) {
        filePreviewVisual.replaceChildren();
        filePreviewVisual.hidden = true;
    }
    updateSendButton();
}

function convertFileToBase64(file) {
    return new Promise((resolve, reject) => {
        const reader = new FileReader();

        reader.onload = () => resolve(reader.result);
        reader.onerror = () => reject(
            new Error('첨부파일을 읽지 못했습니다.')
        );

        reader.readAsDataURL(file);
    });
}

function createMessageId() {
    return window.crypto?.randomUUID?.() || `${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

function conversationCacheKey(threadId = currentThreadId) {
    return `${currentUserKey}:${threadId === null ? 'draft' : threadId}`;
}

function activeCacheStorageKey() {
    return `isf-active-conversation:${currentUserKey}`;
}

function setActiveConversationKey() {
    localStorage.setItem(activeCacheStorageKey(), threadIdStorageValue(currentThreadId));
}

function threadIdStorageValue(threadId) {
    return threadId === null ? 'draft' : String(threadId);
}

function openConversationCache() {
    if (cacheDbPromise) return cacheDbPromise;
    cacheDbPromise = new Promise((resolve, reject) => {
        const request = indexedDB.open('isf-chat-cache-v1', 1);
        request.onupgradeneeded = () => {
            const db = request.result;
            if (!db.objectStoreNames.contains('conversations')) {
                db.createObjectStore('conversations', { keyPath: 'key' });
            }
        };
        request.onsuccess = () => resolve(request.result);
        request.onerror = () => reject(request.error);
    });
    return cacheDbPromise;
}

async function persistCurrentConversation(dirty = true) {
    if (!currentMessages.length) return;
    const key = conversationCacheKey();
    const record = {
        key,
        threadId: currentThreadId,
        messages: currentMessages,
        serverVersion: currentServerVersion,
        revision: currentRevision,
        dirty,
        updatedAt: Date.now(),
    };
    try {
        const db = await openConversationCache();
        await new Promise((resolve, reject) => {
            const tx = db.transaction('conversations', 'readwrite');
            tx.objectStore('conversations').put(record);
            tx.oncomplete = resolve;
            tx.onerror = () => reject(tx.error);
            tx.onabort = () => reject(tx.error);
        });
        setActiveConversationKey();
        if (dirty) setSyncStatus('브라우저에 임시 저장했습니다. 잠시 뒤 대화 묶음을 서버에 저장합니다.');
    } catch (error) {
        console.error('브라우저 임시 대화 저장 실패:', error);
        setSyncStatus('브라우저 임시 저장에 실패했습니다. 새로고침 전에 대화 내용을 복사해 주세요.');
    }
}

async function readCachedConversation(threadId) {
    try {
        const db = await openConversationCache();
        return await new Promise((resolve, reject) => {
            const request = db.transaction('conversations', 'readonly')
                .objectStore('conversations').get(conversationCacheKey(threadId));
            request.onsuccess = () => resolve(request.result || null);
            request.onerror = () => reject(request.error);
        });
    } catch (error) {
        console.error('브라우저 임시 대화 조회 실패:', error);
        return null;
    }
}

async function deleteCachedConversation(threadId) {
    try {
        const db = await openConversationCache();
        const keys = [conversationCacheKey(threadId)];
        if (threadId === null) keys.push(conversationCacheKey(null));
        await new Promise((resolve, reject) => {
            const tx = db.transaction('conversations', 'readwrite');
            keys.forEach((key) => tx.objectStore('conversations').delete(key));
            tx.oncomplete = resolve;
            tx.onerror = () => reject(tx.error);
        });
    } catch (error) {
        console.error('브라우저 임시 대화 삭제 실패:', error);
    }
}

async function restoreActiveConversation() {
    try {
        const active = localStorage.getItem(activeCacheStorageKey());
        if (!active) return;
        const threadId = active === 'draft' ? null : Number(active);
        const record = await readCachedConversation(threadId);
        if (!record?.messages?.length) return;
        if (threadId !== null) {
            await loadChatThread(threadId);
            return;
        }
        currentThreadId = record.threadId ?? null;
        currentMessages = record.messages;
        currentServerVersion = record.serverVersion || 0;
        currentRevision = record.revision || 0;
        messages.innerHTML = '';
        renderSavedMessages();
        setActiveHistoryItem();
        if (record.dirty) scheduleConversationSync(1000);
    } catch (error) {
        console.error('임시 대화 복구 실패:', error);
    }
}

function scheduleConversationSync(delay = 18000) {
    if (syncTimer) clearTimeout(syncTimer);
    if (!currentMessages.length || currentThreadId === null) return;
    syncTimer = setTimeout(() => flushConversation(), delay);
    if (currentMessages.length >= 4) {
        clearTimeout(syncTimer);
        syncTimer = setTimeout(() => flushConversation(), 1500);
    }
}

async function flushConversation() {
    if (syncTimer) {
        clearTimeout(syncTimer);
        syncTimer = null;
    }
    if (!currentMessages.length) return;
    await persistCurrentConversation(true);
    if (currentThreadId === null) {
        setSyncStatus('브라우저에 임시 저장 중입니다. AI 응답 뒤 서버로 묶어 저장합니다.');
        return;
    }
    if (!navigator.onLine) {
        setSyncStatus('오프라인입니다. 브라우저 임시본을 보관하고 연결 복구 후 다시 저장합니다.');
        return;
    }
    if (syncInFlight) {
        await syncInFlight;
        return;
    }

    const threadId = currentThreadId;
    const revision = currentRevision;
    const serverVersion = currentServerVersion;
    const messagesToSync = currentMessages.map((item) => ({ ...item }));
    const key = conversationCacheKey(threadId);
    syncInFlight = (async () => {
        try {
            const response = await fetch(`/api/chats/${threadId}/sync`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                credentials: 'same-origin',
                body: JSON.stringify({
                    messages: messagesToSync,
                    expected_version: serverVersion,
                }),
            });
            const data = await response.json();
            if (!response.ok) {
                console.warn('대화 묶음 동기화 보류:', data.message || response.status);
                setSyncStatus(`${data.message || '서버 저장이 보류되었습니다.'} 브라우저 임시본은 유지됩니다.`);
                return;
            }
            const db = await openConversationCache();
            await new Promise((resolve, reject) => {
                const tx = db.transaction('conversations', 'readwrite');
                const store = tx.objectStore('conversations');
                const request = store.get(key);
                request.onsuccess = () => {
                    const record = request.result;
                    if (record) {
                        record.serverVersion = data.version;
                        if (record.revision === revision) record.dirty = false;
                        store.put(record);
                    }
                };
                tx.oncomplete = resolve;
                tx.onerror = () => reject(tx.error);
            });
            if (currentThreadId === threadId) {
                currentServerVersion = data.version;
                void loadChatHistory();
                if (currentRevision !== revision) {
                    setSyncStatus('이전 묶음 저장 완료. 새 메시지를 이어서 서버에 저장합니다.');
                    scheduleConversationSync();
                } else {
                    setSyncStatus('대화가 서버에 저장되었습니다.');
                }
            }
        } catch (error) {
            console.error('대화 묶음 동기화 실패. 브라우저 임시본은 유지합니다:', error);
            setSyncStatus('서버 저장에 실패했습니다. 브라우저 임시본을 보관하고 재시도합니다.');
        } finally {
            syncInFlight = null;
        }
    })();
    await syncInFlight;
}

function setSyncStatus(text) {
    if (syncStatus) syncStatus.textContent = text;
}

function persistAndBeacon() {
    if (!currentMessages.length) return;
    persistCurrentConversation(true);
    if (currentThreadId === null || !navigator.onLine) return;
    const payload = JSON.stringify({
        messages: currentMessages,
        expected_version: currentServerVersion,
    });
    navigator.sendBeacon(
        `/api/chats/${currentThreadId}/sync`,
        new Blob([payload], { type: 'application/json' })
    );
}



let activeActionMenu = null;

function closeActionMenu() {
    activeActionMenu?.remove();
    activeActionMenu = null;
}

function openActionMenu(button, actions) {
    const wasOpen = activeActionMenu?.anchor === button;
    closeActionMenu();
    if (wasOpen) return;

    const menu = document.createElement('div');
    menu.className = 'isf-action-menu';
    menu.anchor = button;

    Object.assign(menu.style, {
        position: 'fixed',
        zIndex: '10000',
        minWidth: '190px',
        padding: '6px',
        borderRadius: '12px',
        background: '#ffffff',
        color: '#202938',
        boxShadow: '0 8px 28px rgba(0,0,0,.18)',
        border: '1px solid #e5e7eb'
    });

    actions.forEach(({ label, action, danger }) => {
        if (danger && menu.children.length) {
            const divider = document.createElement('div');
            divider.style.cssText = 'height:1px;background:#e5e7eb;margin:6px 4px;';
            menu.appendChild(divider);
        }
        const item = document.createElement('button');
        item.type = 'button';
        item.textContent = label;

        Object.assign(item.style, {
            display: 'block',
            width: '100%',
            padding: '11px 12px',
            border: '0',
            borderRadius: '8px',
            background: 'transparent',
            color: danger ? '#dc2626' : '#202938',
            textAlign: 'left',
            cursor: 'pointer',
            fontSize: '14px'
        });

        item.addEventListener('mouseenter', () => {
            item.style.background = '#f1f5f9';
        });
        item.addEventListener('mouseleave', () => {
            item.style.background = 'transparent';
        });
        item.addEventListener('click', async (event) => {
            event.stopPropagation();
            closeActionMenu();
            await action();
        });
        menu.appendChild(item);
    });

    document.body.appendChild(menu);

    const rect = button.getBoundingClientRect();
    const width = menu.offsetWidth;
    const height = menu.offsetHeight;

    menu.style.left = Math.max(
        8, Math.min(rect.right - width, window.innerWidth - width - 8)
    ) + 'px';

    menu.style.top = (
        rect.bottom + height + 8 <= window.innerHeight
            ? rect.bottom + 4
            : Math.max(8, rect.top - height - 4)
    ) + 'px';

    activeActionMenu = menu;
}

window.openActionMenu = openActionMenu;

document.addEventListener('click', (event) => {
    if (activeActionMenu &&
        !activeActionMenu.contains(event.target) &&
        !event.target.closest('.history-delete-btn')) {
        closeActionMenu();
    }
});

document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') closeActionMenu();
});

function getPinnedChats() {
    try {
        return JSON.parse(localStorage.getItem(
            `isf-pinned-chats:${currentUserKey}`
        ) || '[]');
    } catch {
        return [];
    }
}

function togglePinnedChat(threadId) {
    const pinned = getPinnedChats();
    const id = Number(threadId);
    const next = pinned.includes(id)
        ? pinned.filter(value => value !== id)
        : [...pinned, id];

    localStorage.setItem(
        `isf-pinned-chats:${currentUserKey}`,
        JSON.stringify(next)
    );
    renderChatHistory();
}


function showChatMenu(button, thread) {
    if (isSending) return;

    const pinned = getPinnedChats().includes(Number(thread.id));

    openActionMenu(button, [
        {
            label: pinned ? '\uACE0\uC815 \uD574\uC81C' : '\uACE0\uC815',
            action: () => togglePinnedChat(thread.id)
        },
        {
            label: '\uC774\uB984 \uBCC0\uACBD',
            action: async () => {
                const name = prompt('\uC0C8 \uB300\uD654 \uC774\uB984', thread.title);
                if (!name?.trim()) return;

                await updateManagement(
                    `/api/chats/${thread.id}/title`,
                    'PATCH',
                    { name: name.trim() }
                );
            }
        },
        {
            label: '\uD504\uB85C\uC81D\uD2B8\uB85C \uC774\uB3D9',
            action: () => showProjectChoices(button, thread)
        },
        {
            label: '\uC0AD\uC81C',
            danger: true,
            action: async () => {
                if (confirm(`'${thread.title}' \uB300\uD654\uB97C \uC0AD\uC81C\uD558\uC2DC\uACA0\uC2B5\uB2C8\uAE4C?`)) {
                    await deleteChatThread(thread.id);
                }
            }
        }
    ]);
}


function showProjectChoices(button, thread) {
    const actions = [
        {
            label: '\uBBF8\uBD84\uB958\uB85C \uC774\uB3D9',
            action: () => moveChatToProject(thread.id, null)
        },
        ...projects.map(project => ({
            label: project.name,
            action: () => moveChatToProject(thread.id, project.id)
        }))
    ];

    openActionMenu(button, actions);
}

async function moveChatToProject(threadId, projectId) {
    const success = await updateManagement(
        `/api/chats/${threadId}/project`,
        'PATCH',
        { project_id: projectId }
    );

    if (success) {
        currentChatProjectId = projectId;
        setActiveHistoryItem();
    }
}



function showProjectMenu(button, project) {
    if (isSending) return;

    openActionMenu(button, [
        {
            label: '\uC774\uB984 \uBCC0\uACBD',
            action: async () => {
                const name = prompt('\uC0C8 \uD504\uB85C\uC81D\uD2B8 \uC774\uB984', project.name);
                if (!name?.trim()) return;

                await updateManagement(
                    `/api/projects/${project.id}`,
                    'PATCH',
                    { name: name.trim() }
                );
            }
        },
        {
            label: '\uD504\uB85C\uC81D\uD2B8 \uC804\uCCB4 \uC0AD\uC81C',
            danger: true,
            action: () => deleteProject(project, true)
        }
    ]);
}

async function deleteProject(project, deleteChats) {
    const message = deleteChats
        ? `'${project.name}' \uD504\uB85C\uC81D\uD2B8\uC640 \uC18C\uC18D \uB300\uD654\uB97C \uBAA8\uB450 \uC0AD\uC81C\uD558\uC2DC\uACA0\uC2B5\uB2C8\uAE4C?`
        : `'${project.name}' \uD504\uB85C\uC81D\uD2B8\uB9CC \uC0AD\uC81C\uD558\uC2DC\uACA0\uC2B5\uB2C8\uAE4C?\n\uB300\uD654\uB294 \uBBF8\uBD84\uB958\uB85C \uB0A8\uC2B5\uB2C8\uB2E4.`;

    if (!confirm(message)) return;

    const affected = chatThreads.filter(
        thread => Number(thread.project_id) === Number(project.id)
    );

    const success = await updateManagement(
        `/api/projects/${project.id}`,
        'DELETE',
        { delete_chats: deleteChats },
        false
    );

    if (!success) return;

    if (deleteChats) {
        for (const thread of affected) {
            await deleteCachedConversation(thread.id);
        }

        if (affected.some(
            thread => Number(thread.id) === Number(currentThreadId)
        )) {
            currentThreadId = null;
            currentMessages = [];
            currentServerVersion = 0;
            currentRevision = 0;
            setActiveConversationKey();
            createWelcomeScreen();
        }
    }

    selectedProjectId = null;
    currentChatProjectId = null;
    await loadChatHistory();
    setActiveHistoryItem();
}

async function updateManagement(url, method, body, reload = true) {
    try {
        const response = await fetch(url, {
            method,
            credentials: 'same-origin',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(body)
        });

        const data = await response.json();

        if (!response.ok) {
            alert(data.message || '??? ???? ?????.');
            return false;
        }

        if (reload) await loadChatHistory();
        return true;
    } catch (error) {
        console.error('?? ?? ??:', error);
        alert('?? ? ??? ??????.');
        return false;
    }
}


let selectedProviders = ['gpt'];

(() => {
    const toggle = document.getElementById('multiModelToggle');
    const menu = document.getElementById('multiModelMenu');
    const label = document.getElementById('multiModelLabel');
    const apply = document.getElementById('applyModels');

    if (!toggle || !menu || !label || !apply || !modelSelect) return;

    const inputs = Array.from(menu.querySelectorAll('input'));

    function setMenu(open) {
        menu.hidden = !open;
        toggle.setAttribute('aria-expanded', String(open));
    }

    function updateModels() {
        selectedProviders = inputs
            .filter(input => input.checked)
            .map(input => input.value);

        inputs.forEach(input => {
            input.disabled =
                selectedProviders.length === 1 && input.checked;
        });

        modelSelect.value = selectedProviders[0];

        const names = selectedProviders.map(provider =>
            Array.from(modelSelect.options)
                .find(option => option.value === provider).text
        );

        label.textContent = names.length === 1
            ? names[0]
            : selectedProviders.map(provider => ({
                gpt: 'GPT',
                claude: 'Claude',
                gemini: 'Gemini'
            })[provider]).join(' + ');

        if (selectedModel) {
            selectedModel.textContent = names.join(', ') + ' 사용 중';
        }
    }

    toggle.addEventListener('click', () => {
        setMenu(menu.hidden);
    });

    inputs.forEach(input => {
        input.addEventListener('change', updateModels);
    });

    apply.addEventListener('click', () => setMenu(false));

    document.addEventListener('click', event => {
        if (!toggle.contains(event.target) && !menu.contains(event.target)) {
            setMenu(false);
        }
    });

    document.addEventListener('keydown', event => {
        if (event.key === 'Escape') setMenu(false);
    });

    updateModels();
})();

function selectComparisonAnswer(grid, card, provider, userMessageId) {
    if (isSending) return;

    const group = currentMessages.filter(item =>
        item.role === 'assistant' &&
        item.comparison_group_id === userMessageId
    );

    if (!group.some(item => item.provider === provider)) return;

    group.forEach(item => {
        item.comparison_selected = item.provider === provider;
    });

    selectedProviders = [provider];
    modelSelect.value = provider;

    document.querySelectorAll('#multiModelMenu input[type="checkbox"]').forEach(input => {
        input.checked = input.value === provider;
        input.disabled = input.checked;
    });

    const label = document.getElementById('multiModelLabel');

    if (label) {
        label.textContent = modelSelect.options[modelSelect.selectedIndex].text;
    }

    updateSelectedModelText();
    renderSavedMessages();

    currentRevision += 1;
    void persistCurrentConversation(true);
    scheduleConversationSync();

    messageInput?.focus();
}

function renderSavedMessages() {
    messages.innerHTML = '';

    const renderedGroups = new Set();

    function renderSingle(msg) {
        addMessage(
            msg.role,
            msg.content,
            msg.role === 'assistant' ? msg.provider : '',
            msg.assets || [],
            msg.attachment || (
                msg.attachment_name
                    ? { name: msg.attachment_name }
                    : null
            ),
            Boolean(msg.incomplete)
        );
    }

    currentMessages.forEach(msg => {
        const groupId = msg.comparison_group_id;

        if (msg.role !== 'assistant' || !groupId) {
            if (msg.comparison_selected !== false) {
                renderSingle(msg);
            }
            return;
        }

        if (renderedGroups.has(groupId)) return;
        renderedGroups.add(groupId);

        const group = currentMessages.filter(item =>
            item.role === 'assistant' &&
            item.comparison_group_id === groupId
        );

        const selected = group.find(
            item => item.comparison_selected === true
        );

        if (selected) {
            renderSingle(selected);
            return;
        }

        removeWelcomeScreen();

        const grid = document.createElement('div');
        grid.className = 'comparison-grid';
        grid.style.setProperty('--model-count', group.length);

        group.forEach(item => {
            const card = document.createElement('article');
            card.className = 'comparison-card';
            card.dataset.provider = normalizeAiProvider(item.provider);

            const heading = document.createElement('strong');
            heading.className = 'comparison-heading';
            heading.textContent = item.provider.toUpperCase();

            const body = document.createElement('div');
            body.className = 'message-text';
            body.dataset.provider = normalizeAiProvider(item.provider);

            renderMessageText(body, item.content, 'assistant');

            const button = document.createElement('button');
            button.type = 'button';
            button.className = 'comparison-select-button';
            button.textContent = '이 답변으로 계속하기';

            button.addEventListener('click', () => {
                selectComparisonAnswer(
                    grid, card, item.provider, groupId
                );
            });

            card.append(heading, body, button);
            grid.appendChild(card);
        });

        messages.appendChild(grid);
    });

    messages.scrollTop = messages.scrollHeight;
}
