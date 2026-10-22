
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

async function handleSignup(event) {
    event.preventDefault();

    const username = document.getElementById('username').value.trim();
    const email = document.getElementById('email').value.trim();
    const password = document.getElementById('password').value;
    const confirmPassword = document.getElementById('confirmPassword').value;
    const termsChecked = document.getElementById('terms').checked;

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

    if (password !== confirmPassword) {
        alert('비밀번호가 일치하지 않습니다.');
        document.getElementById('confirmPassword').focus();
        return;
    }

    if (!termsChecked) {
        alert('약관 동의를 체크해 주세요.');
        document.getElementById('terms').focus();
        return;
    }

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

document.querySelectorAll(".password-toggle").forEach(button => {
    button.addEventListener("click", () => {
        const input = document.getElementById(button.dataset.target);

        if (!input) return;

        const isVisible = input.type === "password";

        input.type = isVisible ? "text" : "password";

        button.classList.toggle("is-visible", isVisible);
        button.setAttribute("aria-pressed", String(isVisible));
        button.setAttribute(
            "aria-label",
            isVisible ? "비밀번호 숨기기" : "비밀번호 표시"
        );
    });
});
