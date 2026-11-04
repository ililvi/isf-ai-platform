// ==========================================================
// SIGNUP PAGE (회원가입 전용 동작 및 유효성 검사)
// ==========================================================

// 1. 비밀번호 실시간 일치 검증
function validatePassword() {
    const pw = document.getElementById('password').value;
    const confirmPw = document.getElementById('confirmPassword').value;
    const pwError = document.getElementById('pwError');

    if (confirmPw && pw !== confirmPw) {
        pwError.style.display = 'block';
        return false;
    } else {
        pwError.style.display = 'none';
        return true;
    }
}

// 2. 이메일 실시간 중복 확인 (입력창 포커스 해제 시 작동)
async function checkEmailDuplicate() {
    const emailInput = document.getElementById('email');
    const emailError = document.getElementById('emailError');
    const email = emailInput.value.trim();

    if (!email) return;

    try {
        const response = await fetch(`/api/check-email?email=${encodeURIComponent(email)}`);
        const data = await response.json();

        if (data.isDuplicate) {
            emailError.style.display = 'block';
            emailError.innerText = '이미 등록된 이메일 계정입니다.';
        } else {
            emailError.style.display = 'none';
        }
    } catch (error) {
        console.error('이메일 중복 확인 오류:', error);
    }
}

// 3. 회원가입 제출 시 유효성 검사 및 DB 연동 요청
async function handleSignup(event) {
    event.preventDefault(); // 폼 기본 제출 동작 방지

    const username = document.getElementById('username').value.trim();
    const email = document.getElementById('email').value.trim();
    const password = document.getElementById('password').value;
    const confirmPassword = document.getElementById('confirmPassword').value;
    const termsChecked = document.getElementById('terms').checked;

    // 1) 빈칸 유효성 검사
    if (!username) {
        alert('이름을 입력해 주세요.');
        document.getElementById('username').focus();
        return;
    }

    if (!email) {
        alert('이메일을 입력해 주세요.');
        document.getElementById('email').focus();
        return;
    }

    if (!password) {
        alert('비밀번호를 입력해 주세요.');
        document.getElementById('password').focus();
        return;
    }

    if (!confirmPassword) {
        alert('비밀번호 재확인을 입력해 주세요.');
        document.getElementById('confirmPassword').focus();
        return;
    }

    // 2) 비밀번호 일치 확인
    if (password !== confirmPassword) {
        alert('비밀번호가 일치하지 않습니다.');
        document.getElementById('confirmPassword').focus();
        return;
    }

    // 3) 약관 동의 체크 확인
    if (!termsChecked) {
        alert('약관 동의를 체크해 주세요.');
        document.getElementById('terms').focus();
        return;
    }

    // 4) 백엔드 API 서버 전송
    try {
        const response = await fetch('/api/signup', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                username: username,
                email: email,
                password: password
            })
        });

        const data = await response.json();

        if (response.ok) {
            alert('회원가입이 완료되었습니다! 로그인 페이지로 이동합니다.');
            window.location.href = '/login.html';
        } else {
            alert(data.message || '회원가입 처리 중 오류가 발생했습니다.');
        }
    } catch (error) {
        console.error('Sign up error:', error);
        alert('서버와 통신할 수 없습니다.');
    }
}