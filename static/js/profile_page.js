document.addEventListener('DOMContentLoaded', () => {
    fetchUserProfile();
    fetchTokenUsage();
    checkSavedApiKeyStatus(); // 서버 세션 기반 연결 상태 확인

    const apiKeyForm = document.getElementById('apiKeyForm');
    if (apiKeyForm) {
        apiKeyForm.addEventListener('submit', saveApiKey);
    }
});

// 내 정보 조회
async function fetchUserProfile() {
    try {
        const response = await fetch('/api/user/me');
        if (response.ok) {
            const data = await response.json();
            const emailElem = document.getElementById('userEmail');
            const createdElem = document.getElementById('createdAt');
            if (emailElem) emailElem.innerText = data.email || '-';
            if (createdElem) createdElem.innerText = data.created_at || '-';
        }
    } catch (e) {
        console.error('사용자 정보 조회 실패:', e);
    }
}

// 비밀번호 보기/숨기기
function toggleKeyVisibility() {
    const input = document.getElementById('apiKeyInput');
    const btn = document.getElementById('toggleKeyBtn');
    if (input) {
        if (input.type === 'password') {
            input.type = 'text';
            if (btn) btn.innerText = '숨기기';
        } else {
            input.type = 'password';
            if (btn) btn.innerText = '보기';
        }
    }
}

// 🌟 현재 로그인된 계정의 서버 세션 API 키 연결 상태 조회 (브라우저 공유 문제 해결)
async function checkSavedApiKeyStatus() {
    try {
        const response = await fetch('/api/user/key/status');
        if (response.ok) {
            const data = await response.json();
            if (data.connected && data.models) {
                showStatusCard(data.models);
            } else {
                hideStatusCard();
            }
        }
    } catch (e) {
        console.error('키 상태 조회 실패:', e);
        hideStatusCard();
    }
}

// UI 카드 표시
function showStatusCard(modelsArray) {
    const statusCard = document.getElementById('apiKeyStatusCard');
    const modelsElem = document.getElementById('availableModels');
    
    if (statusCard && modelsElem) {
        statusCard.style.display = 'block';
        modelsElem.innerText = modelsArray.join(', ');
    }
}

// UI 카드 숨기기
function hideStatusCard() {
    const statusCard = document.getElementById('apiKeyStatusCard');
    if (statusCard) {
        statusCard.style.display = 'none';
    }
}

// API 키 저장 및 연결
async function saveApiKey(event) {
    event.preventDefault();
    const apiKeyInput = document.getElementById('apiKeyInput');
    const apiKey = apiKeyInput ? apiKeyInput.value.trim() : '';

    if (!apiKey) {
        alert('API 키를 입력해주세요.');
        return;
    }

    try {
        const response = await fetch('/api/user/key', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ provider: 'gemini', apiKey })
        });

        const result = await response.json();

        if (response.ok && result.status === 'success') {
            alert(result.message || 'API 키가 검증되었습니다.');
            if (apiKeyInput) apiKeyInput.value = '';

            const availableModels = result.info?.available_models || [];
            showStatusCard(availableModels);
            fetchTokenUsage();
        } else {
            alert(result.message || '유효하지 않은 API 키입니다.');
        }
    } catch (e) {
        console.error(e);
        alert('서버 통신 중 오류가 발생했습니다.');
    }
}

// 토큰 사용량 & 요청 횟수 조회
async function fetchTokenUsage() {
    try {
        const response = await fetch('/api/user/usage');
        if (response.ok) {
            const data = await response.json();
            const usedElem = document.getElementById('usedTokens');
            const countElem = document.getElementById('requestCount');

            if (usedElem) usedElem.innerText = (data.used || 0).toLocaleString();
            if (countElem) countElem.innerText = (data.request_count || 0).toLocaleString();
        }
    } catch (e) {
        console.error('사용량 조회 실패:', e);
    }
}