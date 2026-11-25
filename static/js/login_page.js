// LOGIN PAGE 

async function handleLogin(event) {
    event.preventDefault(); 

    const loginId = document.getElementById('email').value.trim();
    const password = document.getElementById('password').value;

    // 1. 유효성 검사
    if (!loginId) {
        alert('아이디 또는 이메일을 입력해 주세요.');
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
            body: JSON.stringify({ login_id: loginId, password: password })
        });

        const data = await response.json();

        if (response.ok) {
            alert('로그인되었습니다!');
            // 로그인 성공 시 메인 화면으로 이동
            window.location.href = data.isAdmin ? '/admin' : '/';
        } else {
            alert(data.message || '아이디(또는 이메일) 또는 비밀번호가 일치하지 않습니다.');
        }
    } catch (error) {
        console.error('로그인 요청 오류:', error);
        alert('서버와 통신 중 오류가 발생했습니다.');
    }
}

document.getElementById('googleLoginBtn')?.addEventListener('click', () => {
    // Flask 서버의 Google OAuth 인증 주소로 이동
    window.location.href = '/auth/google';
});


function initShowcaseSlider() {
    const slider = document.getElementById('showcaseSlider');
    const slides = document.querySelectorAll('.showcase-slide');
    const dots = document.querySelectorAll('.showcase-dot');

    if (!slider || !slides.length || slides.length !== dots.length) {
        return;
    }

    let currentSlide = 0;
    let slideTimer = null;

    const reducedMotion = window.matchMedia(
        '(prefers-reduced-motion: reduce)'
    ).matches;

    function showSlide(index) {
        currentSlide = (index + slides.length) % slides.length;

        slides.forEach((slide, i) => {
            const active = i === currentSlide;
            slide.classList.toggle('active', active);
            slide.setAttribute('aria-hidden', String(!active));
        });

        dots.forEach((dot, i) => {
            const active = i === currentSlide;
            dot.classList.toggle('active', active);

            if (active) {
                dot.setAttribute('aria-current', 'true');
            } else {
                dot.removeAttribute('aria-current');
            }
        });
    }

    function stopSlider() {
        if (slideTimer !== null) {
            clearInterval(slideTimer);
            slideTimer = null;
        }
    }

    function startSlider() {
        stopSlider();

        if (reducedMotion || document.hidden) {
            return;
        }

        slideTimer = setInterval(() => {
            showSlide(currentSlide + 1);
        }, 3000);
    }

    dots.forEach((dot, index) => {
        dot.addEventListener('click', () => {
            showSlide(index);
            startSlider();
        });
    });

    const showcase = slider.closest('.showcase');

    if (showcase) {
        showcase.addEventListener('mouseenter', stopSlider);
        showcase.addEventListener('mouseleave', startSlider);
        showcase.addEventListener('focusin', stopSlider);
        showcase.addEventListener('focusout', (event) => {
            if (!showcase.contains(event.relatedTarget)) {
                startSlider();
            }
        });
    }

    document.addEventListener('visibilitychange', () => {
        if (document.hidden) {
            stopSlider();
        } else {
            startSlider();
        }
    });

    showSlide(0);
    startSlider();
}

if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initShowcaseSlider);
} else {
    initShowcaseSlider();
}
