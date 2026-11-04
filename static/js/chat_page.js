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
const removeFileBtn = document.getElementById('removeFileBtn');
const syncStatus = document.getElementById('syncStatus');

let selectedFile = null;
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

document.addEventListener('DOMContentLoaded', async () => {
    await checkAuthStatus();
    await loadChatHistory();
    await restoreActiveConversation();
    setupProfileMenu();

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

            if (fileNameDisplay) {
                fileNameDisplay.textContent = `📎 ${file.name}`;
            }

            if (filePreviewContainer) {
                filePreviewContainer.style.display = 'flex';
            }

            updateSendButton();
        });
    }

    if (removeFileBtn) {
        removeFileBtn.addEventListener('click', clearSelectedFile);
    }

    connectExampleButtons();
    updateSelectedModelText();
    updateSendButton();

    window.addEventListener('online', () => flushConversation());
    document.addEventListener('visibilitychange', () => {
        if (document.visibilityState === 'hidden') flushConversation();
    });
    window.addEventListener('pagehide', persistAndBeacon);
});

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

async function loadChatHistory() {
    if (!historyList) return;

    try {
        const response = await fetch('/api/chats');

        if (!response.ok) {
            historyList.innerHTML =
                '<p class="empty-message">저장된 대화가 없습니다.</p>';
            return;
        }

        const data = await response.json();
        historyList.innerHTML = '';

        if (data.threads && data.threads.length > 0) {
            data.threads.forEach((thread) => {
                const item = document.createElement('div');
                item.className = 'history-item';
                item.dataset.conversationId = thread.id;

                const titleSpan = document.createElement('span');
                titleSpan.className = 'history-title';
                titleSpan.textContent = thread.title;

                titleSpan.addEventListener('click', () => {
                    if (isSending) return;
                    loadChatThread(thread.id);
                });

                const deleteBtn = document.createElement('button');
                deleteBtn.type = 'button';
                deleteBtn.className = 'history-delete-btn';
                deleteBtn.title = '대화 삭제';
                deleteBtn.setAttribute('aria-label', '대화 삭제');
                deleteBtn.textContent = '🗑️';

                deleteBtn.addEventListener('click', (event) => {
                    event.stopPropagation();

                    if (confirm(`'${thread.title}' 대화를 삭제하시겠습니까?`)) {
                        deleteChatThread(thread.id);
                    }
                });

                item.appendChild(titleSpan);
                item.appendChild(deleteBtn);
                historyList.appendChild(item);
            });

            setActiveHistoryItem();
        } else {
            historyList.innerHTML =
                '<p class="empty-message">저장된 대화가 없습니다.</p>';
        }
    } catch (error) {
        console.error('대화 목록 로드 실패:', error);

        historyList.innerHTML =
            '<p class="empty-message">대화 목록을 불러오지 못했습니다.</p>';
    }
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
            currentMessages.forEach((msg) => {
                addMessage(
                    msg.role,
                    msg.content,
                    msg.role === 'assistant' ? msg.provider : '',
                    msg.assets || [],
                    msg.attachment || (msg.attachment_name ? { name: msg.attachment_name } : null)
                );
            });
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

    await flushConversation();
    currentThreadId = null;
    currentMessages = [];
    currentServerVersion = 0;
    currentRevision = 0;
    setActiveConversationKey();
    createWelcomeScreen();
    clearSelectedFile();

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
}

async function handleSendMessage(event) {
    if (event) {
        event.preventDefault();
    }

    if (!messageInput || !messages || isSending) return;

    const text = messageInput.value.trim();

    if (!text && !selectedFile) return;

    const provider = modelSelect ? modelSelect.value : 'gpt';
    const attachment = selectedFile;

    isSending = true;
    updateSendButton();

    let thinkingIndicator = null;
    let userMessageElement = null;

    try {
        let fileData = null;

        if (attachment) {
            fileData = await convertFileToBase64(attachment);
        }

        const fileToSend = attachment
            ? {
                name: attachment.name,
                mime_type: attachment.type,
                data: fileData
            }
            : null;

        const displayMessage = attachment
            ? `[첨부파일: ${attachment.name}]\n${text}`
            : text;

        const priorHistory = currentMessages.slice();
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
                mime_type: attachment.type,
                size: attachment.size,
                local_url: localAttachmentUrl,
            } : null
        );
        currentRevision += 1;
        await persistCurrentConversation(true);

        messageInput.value = '';
        messageInput.style.height = '34px';
        clearSelectedFile();

        thinkingIndicator = addThinkingIndicator();

        const response = await fetch('/api/chat/send', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                thread_id: currentThreadId,
                message: text,
                model: provider,
                file: fileToSend,
                history: [...priorHistory, currentMessages[currentMessages.length - 1]].slice(-21),
            })
        });

        const data = await response.json();

        if (!response.ok) {
            const failedUserMessage = currentMessages[currentMessages.length - 1];
            if (data.attachment && failedUserMessage?.role === 'user') {
                failedUserMessage.attachment = data.attachment;
                replaceMessageAttachment(userMessageElement, data.attachment);
            }
            if (data.thread_id && currentThreadId === null) {
                currentThreadId = Number(data.thread_id);
                currentServerVersion = data.document_version || 0;
                await deleteCachedConversation(null);
                setActiveConversationKey();
                setActiveHistoryItem();
                await persistCurrentConversation(true);
            }
            throw new Error(
                data.message ||
                data.error ||
                'API 요청에 실패했습니다.'
            );
        }

        const previousThreadId = currentThreadId;
        currentThreadId = data.thread_id;
        if (previousThreadId === null) {
            await deleteCachedConversation(null);
            currentRevision = 0;
        }
        currentServerVersion = data.document_version || currentServerVersion;

        removeThinkingIndicator(thinkingIndicator);
        thinkingIndicator = null;

        addMessage(
            'assistant',
            stripGeneratedAssetLinks(data.reply, data.assets || []),
            data.provider || provider,
            data.assets || []
        );

        const generatedAssets = Array.isArray(data.assets) ? data.assets : [];
        currentMessages.push({
            id: createMessageId(),
            role: 'assistant',
            content: generatedAssets.length
                ? generatedAssets.map((asset) => asset.title).join(' · ')
                : data.reply,
            ...(generatedAssets.length ? { assets: generatedAssets } : {}),
            provider: data.provider || provider,
            model: data.model || '',
            created_at: new Date().toISOString(),
        });
        const sentUserMessage = currentMessages[currentMessages.length - 2];
        if (data.attachment_name) sentUserMessage.attachment_name = data.attachment_name;
        if (data.attachment_text) sentUserMessage.attachment_text = data.attachment_text;
        if (data.attachment) {
            sentUserMessage.attachment = data.attachment;
            replaceMessageAttachment(userMessageElement, data.attachment);
        }
        currentRevision += 1;
        await persistCurrentConversation(true);
        scheduleConversationSync();

        await loadChatHistory();
    } catch (error) {
        console.error('채팅 전송 오류:', error);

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

        isSending = false;
        updateSendButton();

        if (messageInput) {
            messageInput.focus();
        }
    }
}

function addMessage(role, text, modelName = '', assets = [], attachment = null) {
    if (!messages) return;

    removeWelcomeScreen();

    const message = document.createElement('article');
    message.className = `message ${role}`;

    const messageContent = document.createElement('div');
    messageContent.className = 'message-content';

    const content = String(text ?? '');
    const imageRegex = /!\[.*?\]\((https?:\/\/.*?)\)/g;
    const imageMatches = [...content.matchAll(imageRegex)];

    if (imageMatches.length > 0) {
        const cleanText = content.replace(imageRegex, '').trim();

        if (cleanText) {
            const messageText = document.createElement('span');
            messageText.className = 'message-text';
            messageText.textContent = cleanText;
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
    } else {
        const messageText = document.createElement('span');
        messageText.className = 'message-text';
        messageText.textContent = content;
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

    if (role === 'assistant' && modelName !== '오류' && speechAvailable) {
        const speechButton = document.createElement('button');
        speechButton.type = 'button';
        speechButton.className = 'speech-button';
        speechButton.textContent = '🔊 AI 음성 듣기';
        speechButton.title = 'AI 생성 음성으로 답변 듣기';
        speechButton.addEventListener('click', async () => {
            speechButton.disabled = true;
            speechButton.textContent = '음성 생성 중…';
            try {
                const response = await fetch('/api/speech/synthesize', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    credentials: 'same-origin',
                    body: JSON.stringify({ text: content.slice(0, 4000) }),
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
                speechButton.textContent = '🔊 AI 음성 듣기';
                speechButton.disabled = false;
                alert(error.message);
            }
        });
        messageContent.appendChild(speechButton);
    }

    message.appendChild(messageContent);
    messages.appendChild(message);

    messages.scrollTop = messages.scrollHeight;
    return message;
}

function appendMessageAttachment(container, attachment) {
    if (!attachment?.name) return;
    const sourceUrl = attachment.url || attachment.local_url || '';
    const item = document.createElement('div');
    item.className = 'message-attachment';

    if (String(attachment.mime_type || '').startsWith('image/') && sourceUrl) {
        const image = document.createElement('img');
        image.className = 'message-attachment-image';
        image.alt = attachment.name;
        image.loading = 'lazy';
        image.src = sourceUrl;
        item.appendChild(image);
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
    if (!asset?.url || !String(asset.mime_type || '').startsWith('image/')) return;
    const image = document.createElement('img');
    image.alt = asset.title || '생성된 이미지';
    image.loading = 'lazy';
    image.src = asset.url;
    container.appendChild(image);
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

function removeThinkingIndicator(indicator) {
    if (indicator && indicator.isConnected) {
        indicator.remove();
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

            <div class="example-grid">
                <button
                    type="button"
                    class="example-button"
                    data-message="이 프로젝트의 핵심 기능을 정리해줘"
                >
                    <span class="example-icon">01</span>
                    <strong>프로젝트 기능 정리</strong>
                    <small>현재 프로젝트의 핵심 기능을 정리합니다.</small>
                </button>

                <button
                    type="button"
                    class="example-button"
                    data-message="현재 대화 내용을 요약해줘"
                >
                    <span class="example-icon">02</span>
                    <strong>대화 내용 요약</strong>
                    <small>지금까지 진행한 대화를 요약합니다.</small>
                </button>

                <button
                    type="button"
                    class="example-button"
                    data-message="이 대화에 적합한 프로젝트를 추천해줘"
                >
                    <span class="example-icon">03</span>
                    <strong>프로젝트 자동 분류</strong>
                    <small>대화를 분석해 적절한 프로젝트를 추천합니다.</small>
                </button>
            </div>
        </div>
    `;

    connectExampleButtons();
}

function connectExampleButtons() {
    const exampleButtons = document.querySelectorAll('.example-button');

    exampleButtons.forEach((button) => {
        button.addEventListener('click', () => {
            if (!messageInput) return;

            messageInput.value = button.dataset.message || '';
            messageInput.dispatchEvent(new Event('input'));
            messageInput.focus();
        });
    });
}

function updateSendButton() {
    if (!messageInput || !sendButton) return;

    const isEmpty = messageInput.value.trim() === '' && !selectedFile;

    sendButton.disabled = isEmpty || isSending;
}

function updateSelectedModelText() {
    if (!selectedModel || !modelSelect) return;

    const option = modelSelect.options[modelSelect.selectedIndex];

    if (option) {
        selectedModel.textContent = `${option.text} 사용 중`;
    }
}

function clearSelectedFile() {
    selectedFile = null;

    if (fileInput) {
        fileInput.value = '';
    }

    if (filePreviewContainer) {
        filePreviewContainer.style.display = 'none';
    }

    if (fileNameDisplay) {
        fileNameDisplay.textContent = '';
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
        currentMessages.forEach((msg) => addMessage(
            msg.role,
            msg.content,
            msg.role === 'assistant' ? msg.provider : '',
            msg.assets || [],
            msg.attachment || (msg.attachment_name ? { name: msg.attachment_name } : null)
        ));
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
