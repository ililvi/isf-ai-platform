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

let selectedFile = null;
let isSending = false;
let currentThreadId = null;

document.addEventListener('DOMContentLoaded', () => {
    checkAuthStatus();
    loadChatHistory();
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
            if (currentThreadId === threadId) {
                startNewChat();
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
        const response = await fetch(`/api/chats/${threadId}`);
        const data = await response.json();

        if (!response.ok) {
            alert(data.message || '대화를 불러오지 못했습니다.');
            return;
        }

        currentThreadId = threadId;
        messages.innerHTML = '';

        if (data.messages && data.messages.length > 0) {
            data.messages.forEach((msg) => {
                addMessage(
                    msg.role,
                    msg.content,
                    msg.role === 'assistant' ? msg.provider : ''
                );
            });
        } else {
            createWelcomeScreen();
        }

        setActiveHistoryItem();

        if (messageInput) {
            messageInput.focus();
        }
    } catch (error) {
        console.error('대화 세부 내용 로드 실패:', error);
    }
}

function startNewChat() {
    if (isSending) return;

    currentThreadId = null;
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

        addMessage('user', displayMessage);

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
                file: fileToSend
            })
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(
                data.message ||
                data.error ||
                'API 요청에 실패했습니다.'
            );
        }

        currentThreadId = data.thread_id;

        removeThinkingIndicator(thinkingIndicator);
        thinkingIndicator = null;

        addMessage(
            'assistant',
            data.reply,
            data.provider || provider
        );

        await loadChatHistory();
    } catch (error) {
        console.error('채팅 전송 오류:', error);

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

function addMessage(role, text, modelName = '') {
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

    if (role === 'assistant' && modelName) {
        const modelLabel = document.createElement('strong');
        modelLabel.className = 'model-label';
        modelLabel.textContent = String(modelName).toUpperCase();
        messageContent.appendChild(modelLabel);
    }

    message.appendChild(messageContent);
    messages.appendChild(message);

    messages.scrollTop = messages.scrollHeight;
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
