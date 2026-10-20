// ==========================================================
// LOGIN PAGE (로그인 전용 스크립트)
// ==========================================================

async function handleLogin(event) {
    event.preventDefault(); // 폼 기본 제출(페이지 새로고침) 방지

    const email = document.getElementById('email').value.trim();
    const password = document.getElementById('password').value;

    // 1. 유효성 검사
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

    // 2. 백엔드 로그인 API 호출
    try {
        const response = await fetch('/api/login', {
            method: 'POST',
            headers: { 
                'Content-Type': 'application/json' 
            },
            body: JSON.stringify({ email: email, password: password })
        });

        const data = await response.json();

        if (response.ok) {
            alert('로그인되었습니다!');
            // 로그인 성공 시 메인 화면으로 이동
            window.location.href = '/';
        } else {
            alert(data.message || '이메일 또는 비밀번호가 일치하지 않습니다.');
        }
    } catch (error) {
        console.error('로그인 요청 오류:', error);
        alert('서버와 통신 중 오류가 발생했습니다.');
    }
}
// ==========================================================
// GOOGLE LOGIN (Google OAuth 로그인)
// ==========================================================

document.getElementById('googleLoginBtn')?.addEventListener('click', () => {
    // Flask 서버의 Google OAuth 인증 주소로 이동
    window.location.href = '/auth/google';
});
