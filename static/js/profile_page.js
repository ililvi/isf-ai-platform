let profileCsrfToken = '';

document.addEventListener('DOMContentLoaded', () => {
    fetchUserProfile();
    fetchTokenUsage();
    checkSavedApiKeyStatus();

    document.querySelectorAll('.password-toggle').forEach(button => {
        button.addEventListener('click', () => {
            const input = document.getElementById(button.dataset.target);

            if (!input || input.disabled) return;

            const visible = input.type === 'password';
            input.type = visible ? 'text' : 'password';
            button.textContent = visible ? '숨기기' : '보기';
            button.setAttribute(
                'aria-label',
                visible ? '비밀번호 숨기기' : '비밀번호 표시'
            );
        });
    });

    document.getElementById('passwordSetupForm')
        ?.addEventListener('submit', saveAccountPassword);

    const apiKeyForm = document.getElementById('apiKeyForm');

    if (apiKeyForm) {
        apiKeyForm.addEventListener('submit', saveApiKey);
    }
});

async function fetchUserProfile() {
    try {
        const response = await fetch('/api/user/me');

        if (!response.ok) return;

        const data = await response.json();

        const emailElem = document.getElementById('userEmail');
        const createdElem = document.getElementById('createdAt');

        if (emailElem) emailElem.innerText = data.email || '-';
        if (createdElem) createdElem.innerText = data.created_at || '-';

        profileCsrfToken = data.csrf_token || '';

        const googleStatus = document.getElementById('googleLoginStatus');
        const emailStatus = document.getElementById('emailLoginStatus');
        const googleLink = document.getElementById('googleLinkButton');

        const hasGoogle = data.google_connected === true;
        const hasPassword = data.email_login_enabled === true;

        if (googleStatus) {
            googleStatus.textContent = hasGoogle ? '연결됨' : '미연결';
            googleStatus.className = 'status-pill ' +
                (hasGoogle ? 'success' : 'neutral');
        }

        if (emailStatus) {
            emailStatus.textContent = hasPassword ? '활성화' : '미설정';
            emailStatus.className = 'status-pill ' +
                (hasPassword ? 'success' : 'neutral');
        }

        if (googleLink) {
            googleLink.hidden = hasGoogle;
        }

        const currentGroup = document.getElementById('currentPasswordGroup');

        if (currentGroup) {
            currentGroup.hidden = !hasPassword;
        }

        for (const id of ['newPassword', 'confirmNewPassword']) {
            const input = document.getElementById(id);
            if (input) input.disabled = false;
        }

        document.querySelectorAll(
            '#passwordSetupForm .password-toggle'
        ).forEach(button => {
            button.disabled = false;
        });

        const submit = document.getElementById('passwordSubmitBtn');

        if (submit) {
            submit.disabled = false;
            submit.textContent = hasPassword
                ? '비밀번호 변경'
                : '이메일 로그인 설정';
        }
    } catch (error) {
        console.error('사용자 정보 조회 실패:', error);
    }
}

function toggleKeyVisibility() {
    const input = document.getElementById('apiKeyInput');
    const button = document.getElementById('toggleKeyBtn');

    if (!input) return;

    const visible = input.type === 'password';
    input.type = visible ? 'text' : 'password';

    if (button) {
        button.innerText = visible ? '숨기기' : '보기';
    }
}

async function checkSavedApiKeyStatus() {
    try {
        const response = await fetch('/api/user/key/status');

        if (!response.ok) {
            hideStatusCard();
            return;
        }

        const data = await response.json();

        if (data.connected && Array.isArray(data.models)) {
            showStatusCard(data.models);
        } else {
            hideStatusCard();
        }
    } catch (error) {
        console.error('키 상태 조회 실패:', error);
        hideStatusCard();
    }
}

function showStatusCard(modelsArray) {
    const statusCard = document.getElementById('apiKeyStatusCard');
    const modelsElem = document.getElementById('availableModels');

    if (statusCard && modelsElem) {
        statusCard.hidden = false;
        modelsElem.innerText = modelsArray.join(', ');
    }
}

function hideStatusCard() {
    const statusCard = document.getElementById('apiKeyStatusCard');

    if (statusCard) {
        statusCard.hidden = true;
    }
}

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
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                provider: 'gemini',
                apiKey
            })
        });

        const result = await response.json();

        if (response.ok && result.status === 'success') {
            alert(result.message || 'API 키가 검증되었습니다.');

            if (apiKeyInput) {
                apiKeyInput.value = '';
            }

            const availableModels = result.info?.available_models || [];

            showStatusCard(availableModels);
            fetchTokenUsage();
        } else {
            alert(result.message || '유효하지 않은 API 키입니다.');
        }
    } catch (error) {
        console.error(error);
        alert('서버 통신 중 오류가 발생했습니다.');
    }
}

async function fetchTokenUsage() {
    try {
        const response = await fetch('/api/user/usage');

        if (!response.ok) return;

        const data = await response.json();

        const usedElem = document.getElementById('usedTokens');
        const countElem = document.getElementById('requestCount');

        if (usedElem) {
            usedElem.innerText = (data.used || 0).toLocaleString();
        }

        if (countElem) {
            countElem.innerText = (data.request_count || 0).toLocaleString();
        }
    } catch (error) {
        console.error('사용량 조회 실패:', error);
    }
}

async function saveAccountPassword(event) {
    event.preventDefault();

    const submit = document.getElementById('passwordSubmitBtn');
    const feedback = document.getElementById('passwordFeedback');

    const newPassword = document.getElementById('newPassword').value;
    const confirmPassword = document.getElementById('confirmNewPassword').value;
    const currentPassword = document.getElementById('currentPassword').value;

    if (newPassword.length < 8 || newPassword.length > 128) {
        feedback.textContent = '비밀번호는 8~128자로 입력해 주세요.';
        return;
    }

    if (newPassword !== confirmPassword) {
        feedback.textContent = '비밀번호가 일치하지 않습니다.';
        return;
    }

    submit.disabled = true;
    feedback.textContent = '저장 중...';

    try {
        const response = await fetch('/api/user/password', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRF-Token': profileCsrfToken
            },
            body: JSON.stringify({
                current_password: currentPassword,
                new_password: newPassword,
                confirm_password: confirmPassword
            })
        });

        const data = await response.json();

        feedback.textContent = data.message ||
            (response.ok ? '저장되었습니다.' : '저장에 실패했습니다.');

        if (response.ok) {
            profileCsrfToken = data.csrf_token || profileCsrfToken;
            document.getElementById('passwordSetupForm').reset();
            await fetchUserProfile();
        }
    } catch (error) {
        console.error(error);
        feedback.textContent = '서버 통신 중 오류가 발생했습니다.';
    } finally {
        submit.disabled = false;
    }
}
