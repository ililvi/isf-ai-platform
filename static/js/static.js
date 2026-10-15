// ==========================================================
// MAIN CHAT & WORKSPACE UI (통합 프론트엔드 스크립트)
// ==========================================================

// DOM Elements
const chatForm = document.getElementById("chatForm");
const messageInput = document.getElementById("messageInput");
const messages = document.getElementById("messages");
const modelSelect = document.getElementById("modelSelect");
const selectedModel = document.getElementById("selectedModel");
const newChatButton = document.getElementById("newChatButton");
const attachButton = document.getElementById("attachButton");
const sendButton = document.getElementById("sendButton");
const historyList = document.getElementById("historyList");
const fileInput = document.getElementById("fileInput");
const filePreviewContainer = document.getElementById("filePreviewContainer");
const fileNameDisplay = document.getElementById("fileNameDisplay");
const removeFileBtn = document.getElementById("removeFileBtn");

let selectedFile = null;
let isSending = false;
let currentThreadId = null;

// ==========================================================
// 1. 페이지 초기화 및 이벤트 리스너 등록
// ==========================================================
document.addEventListener('DOMContentLoaded', () => {
    // 사용자 인증 상태 및 대화 내역 조회
    checkAuthStatus();
    loadChatHistory();

    // 새 대화 버튼
    if (newChatButton) {
        newChatButton.addEventListener('click', startNewChat);
    }

    // 메시지 전송 폼 이벤트
    if (chatForm) {
        chatForm.addEventListener('submit', handleSendMessage);
    }

    // 엔터키 전송 및 텍스트 리사이즈
    if (messageInput) {
        messageInput.addEventListener('keydown', (e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault();
                chatForm.dispatchEvent(new Event('submit', { cancelable: true, bubbles: true }));
            }
        });

        messageInput.addEventListener('input', () => {
            messageInput.style.height = 'auto';
            messageInput.style.height = `${Math.min(messageInput.scrollHeight, 180)}px`;
            updateSendButton();
        });
    }

    // 모델 변경 선택
    if (modelSelect) {
        modelSelect.addEventListener('change', updateSelectedModelText);
    }

    // 🌟 첨부 버튼 클릭 & 파일 선택 이벤트 연결
    if (attachButton && fileInput) {
        attachButton.addEventListener('click', () => {
            fileInput.click();
        });

        fileInput.addEventListener('change', (e) => {
            if (e.target.files && e.target.files[0]) {
                selectedFile = e.target.files[0];
                if (fileNameDisplay) fileNameDisplay.textContent = `📎 ${selectedFile.name}`;
                if (filePreviewContainer) filePreviewContainer.style.display = 'flex';
                updateSendButton();
            }
        });
    }

    // 🌟 파일 삭제(X) 버튼 이벤트 연결
    if (removeFileBtn) {
        removeFileBtn.addEventListener('click', clearSelectedFile);
    }

    // 사이드바 프로필 드롭다운 토글
    const profileMenuBtn = document.getElementById('profileMenuBtn');
    const profileDropdown = document.getElementById('profileDropdown');

    if (profileMenuBtn && profileDropdown) {
        profileMenuBtn.addEventListener('click', (e) => {
            e.stopPropagation();
            profileDropdown.classList.toggle('show');
        });

        document.addEventListener('click', (e) => {
            if (!profileDropdown.contains(e.target)) {
                profileDropdown.classList.remove('show');
            }
        });
    }

    // 초기 UI 상태 적용
    connectExampleButtons();
    updateSelectedModelText();
    updateSendButton();
});

// ==========================================================
// 2. 인증 상태 & 프로필 관리
// ==========================================================
async function checkAuthStatus() {
    try {
        const response = await fetch('/api/me');
        const data = await response.json();

        const profileText = document.querySelector('.profile-text strong');
        const profileSubtext = document.querySelector('.profile-text span');
        const profileImage = document.querySelector('.profile-image');
        const profileDropdown = document.getElementById('profileDropdown');

        if (data.isLoggedIn) {
            if (profileText) profileText.innerText = `${data.username} 님`;
            if (profileSubtext) profileSubtext.innerText = data.email;
            if (profileImage && data.username) profileImage.innerText = data.username.charAt(0);

            if (profileDropdown) {
                profileDropdown.innerHTML = `
                    <a href="/profile.html" class="dropdown-item">내 정보</a>
                    <a href="#" class="dropdown-item" onclick="handleLogout(event)">로그아웃</a>
                `;
            }
        } else {
            if (profileDropdown) {
                profileDropdown.innerHTML = `
                    <a href="/login.html" class="dropdown-item">로그인</a>
                    <a href="/signup.html" class="dropdown-item">회원가입</a>
                `;
            }
        }
    } catch (error) {
        console.error('인증 상태 확인 오류:', error);
    }
}

async function handleLogout(event) {
    event.preventDefault();
    try {
        const response = await fetch('/api/logout', { method: 'POST' });
        if (response.ok) {
            alert('로그아웃되었습니다.');
            window.location.reload();
        }
    } catch (error) {
        console.error('로그아웃 오류:', error);
    }
}

// ==========================================================
// 3. 최근 대화 스레드 (사이드바) 관리 & 휴지통 삭제
// ==========================================================
async function loadChatHistory() {
    if (!historyList) return;

    try {
        const response = await fetch('/api/chats');
        
        if (!response.ok) {
            historyList.innerHTML = '<p class="empty-message">저장된 대화가 없습니다.</p>';
            return;
        }

        const data = await response.json();
        historyList.innerHTML = '';

        if (data.threads && data.threads.length > 0) {
            data.threads.forEach(thread => {
                const item = document.createElement('div');
                item.className = `history-item ${thread.id === currentThreadId ? 'active' : ''}`;
                item.dataset.conversationId = thread.id;

                // 대화 제목 텍스트
                const titleSpan = document.createElement('span');
                titleSpan.className = 'history-title';
                titleSpan.textContent = thread.title;

                titleSpan.addEventListener('click', () => {
                    if (isSending) return;
                    loadChatThread(thread.id);
                });

                // 🗑️ 오른쪽 끝 휴지통 버튼
                const deleteBtn = document.createElement('button');
                deleteBtn.type = 'button';
                deleteBtn.className = 'history-delete-btn';
                deleteBtn.title = '대화 삭제';
                deleteBtn.innerHTML = '🗑️';

                deleteBtn.addEventListener('click', (e) => {
                    e.stopPropagation(); // 대화창 조회 클릭 이벤트 중첩 방지
                    if (confirm(`'${thread.title}' 대화를 삭제하시겠습니까?`)) {
                        deleteChatThread(thread.id);
                    }
                });

                item.appendChild(titleSpan);
                item.appendChild(deleteBtn);
                historyList.appendChild(item);
            });
        } else {
            historyList.innerHTML = '<p class="empty-message">저장된 대화가 없습니다.</p>';
        }
    } catch (e) {
        console.error('대화 목록 로드 실패:', e);
        historyList.innerHTML = '<p class="empty-message">대화 목록을 불러오지 못했습니다.</p>';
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
    } catch (e) {
        console.error('대화 삭제 오류:', e);
        alert('대화 삭제 중 오류가 발생했습니다.');
    }
}

async function loadChatThread(threadId) {
    try {
        const response = await fetch(`/api/chats/${threadId}`);
        const data = await response.json();

        if (response.ok) {
            currentThreadId = threadId;
            messages.innerHTML = '';

            if (data.messages && data.messages.length > 0) {
                data.messages.forEach(msg => {
                    addMessage(msg.role, msg.content, msg.role === 'assistant' ? msg.provider : '');
                });
            } else {
                createWelcomeScreen();
            }

            setActiveHistoryItem();
            if (messageInput) messageInput.focus();
        } else {
            alert(data.message || '대화를 불러오지 못했습니다.');
        }
    } catch (e) {
        console.error('대화 세부 내용 로드 실패:', e);
    }
}

function startNewChat() {
    if (isSending) return;

    currentThreadId = null;
    createWelcomeScreen();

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
    historyItems.forEach(item => {
        const itemId = Number(item.dataset.conversationId);
        item.classList.toggle('active', itemId === currentThreadId);
    });
}

// ==========================================================
// 4. 메시지 전송 및 화면 렌더링
// ==========================================================
async function handleSendMessage(event) {
    if (event) event.preventDefault();

    const text = messageInput.value.trim();
    if ((!text && !selectedFile) || isSending) return;

    const provider = modelSelect ? modelSelect.value : 'gpt';

    let fileData = null;
    if (selectedFile) {
        fileData = await convertFileToBase64(selectedFile);
    }

    let displayMsg = text;
    if (selectedFile) {
        displayMsg = `[첨부파일: ${selectedFile.name}]
${text}`;
    }
    addMessage('user', displayMsg);

    const fileToSend = selectedFile ? {
        name: selectedFile.name,
        mime_type: selectedFile.type,
        data: fileData
    } : null;

    messageInput.value = '';
    messageInput.style.height = '34px';
    clearSelectedFile();

    isSending = true;
    updateSendButton();

    const thinkingIndicator = addThinkingIndicator();

    try {
        const response = await fetch('/api/chat/send', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                thread_id: currentThreadId,
                message: text,
                model: provider,
                file: fileToSend
            })
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.message || data.error || 'API 요청에 실패했습니다.');
        }

        currentThreadId = data.thread_id;

        removeThinkingIndicator(thinkingIndicator);
        addMessage('assistant', data.reply, data.provider || provider);

        await loadChatHistory();

    } catch (error) {
        console.error('채팅 전송 오류:', error);
        removeThinkingIndicator(thinkingIndicator);
        addMessage('assistant', error.message || '응답을 불러오지 못했습니다.', '오류');
    } finally {
        removeThinkingIndicator(thinkingIndicator);
        isSending = false;
        updateSendButton();
        if (messageInput) messageInput.focus();
    }
}

function addMessage(role, text, modelName = '') {
    removeWelcomeScreen();

    const message = document.createElement('article');
    message.className = `message ${role}`;

    const messageContent = document.createElement('div');
    messageContent.className = 'message-content';

    const imageRegex = /!\[.*?\]\((https?:\/\/.*?)\)/g;
    let hasImage = imageRegex.test(text);

    if (hasImage) {
        const cleanText = text.replace(imageRegex, '').trim();
        if (cleanText) {
            const messageText = document.createElement('span');
            messageText.className = 'message-text';
            messageText.textContent = cleanText;
            messageContent.appendChild(messageText);
        }

        const matches = text.matchAll(/!\[.*?\]\((https?:\/\/.*?)\)/g);
        for (const match of matches) {
            const imgUrl = match[1];

            const imgContainer = document.createElement('div');
            imgContainer.className = 'image-loading-container';

            const loader = document.createElement('div');
            loader.className = 'image-spinner';
            loader.innerHTML = '🎨 AI가 이미지를 그리고 있습니다...';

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
                loader.innerHTML = '⚠️ 이미지 서버 응답이 지연되고 있습니다. 잠시 후 다시 시도해 주세요.';
            };

            img.src = imgUrl;

            imgContainer.appendChild(loader);
            imgContainer.appendChild(img);
            messageContent.appendChild(imgContainer);
        }
    } else {
        const messageText = document.createElement('span');
        messageText.className = 'message-text';
        messageText.textContent = text;
        messageContent.appendChild(messageText);
    }

    if (role === 'assistant' && modelName) {
        const modelLabel = document.createElement('strong');
        modelLabel.className = 'model-label';
        modelLabel.textContent = modelName.toUpperCase();
        messageContent.appendChild(modelLabel);
    }

    message.appendChild(messageContent);
    messages.appendChild(message);
    messages.scrollTop = messages.scrollHeight;
}

function addThinkingIndicator() {
    removeWelcomeScreen();

    const oldIndicator = document.getElementById('thinkingMessage');
    if (oldIndicator) oldIndicator.remove();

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

// ==========================================================
// 5. UI 헬퍼 및 웰컴 스크린
// ==========================================================
function removeWelcomeScreen() {
    const welcome = document.getElementById('welcome');
    if (welcome) welcome.remove();
}

function createWelcomeScreen() {
    messages.innerHTML = `
        <div class="welcome" id="welcome">
            <div class="welcome-logo">ISF</div>
            <h1>무엇을 도와드릴까요?</h1>
            <p>사용할 AI 모델을 선택하고 질문을 입력해 주세요.</p>
            <div class="example-grid">
                <button type="button" class="example-button" data-message="이 프로젝트의 핵심 기능을 정리해줘">
                    <span class="example-icon">01</span>
                    <strong>프로젝트 기능 정리</strong>
                    <small>현재 프로젝트의 핵심 기능을 정리합니다.</small>
                </button>
                <button type="button" class="example-button" data-message="현재 대화 내용을 요약해줘">
                    <span class="example-icon">02</span>
                    <strong>대화 내용 요약</strong>
                    <small>지금까지 진행한 대화를 요약합니다.</small>
                </button>
                <button type="button" class="example-button" data-message="이 대화에 적합한 프로젝트를 추천해줘">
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
    exampleButtons.forEach(button => {
        button.addEventListener('click', () => {
            if (!messageInput) return;
            messageInput.value = button.dataset.message;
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
    selectedModel.textContent = `${modelSelect.options[modelSelect.selectedIndex].text} 사용 중`;
}

function clearSelectedFile() {
    selectedFile = null;
    if (fileInput) fileInput.value = '';
    if (filePreviewContainer) filePreviewContainer.style.display = 'none';
    updateSendButton();
}

function convertFileToBase64(file) {
    return new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(reader.result);
        reader.onerror = error => reject(error);
        reader.readAsDataURL(file);
    });
}