const chatForm =
    document.getElementById("chatForm");

const messageInput =
    document.getElementById("messageInput");

const messages =
    document.getElementById("messages");

const modelSelect =
    document.getElementById("modelSelect");

const selectedModel =
    document.getElementById("selectedModel");

const newChatButton =
    document.getElementById("newChatButton");

const attachButton =
    document.getElementById("attachButton");

const sendButton =
    document.getElementById("sendButton");


function removeWelcomeScreen() {
    const welcome =
        document.getElementById("welcome");

    if (welcome) {
        welcome.remove();
    }
}


function createWelcomeScreen() {
    messages.innerHTML = `
        <div class="welcome" id="welcome">
            <div class="welcome-logo">ISF</div>

            <h1>무엇을 도와드릴까요?</h1>

            <p>
                사용할 AI 모델을 선택하고 질문을 입력해 주세요.
            </p>

            <div class="example-grid">
                <button
                    type="button"
                    class="example-button"
                    data-message="이 프로젝트의 핵심 기능을 정리해줘"
                >
                    <span class="example-icon">01</span>

                    <strong>프로젝트 기능 정리</strong>

                    <small>
                        현재 프로젝트의 핵심 기능을 정리합니다.
                    </small>
                </button>

                <button
                    type="button"
                    class="example-button"
                    data-message="현재 대화 내용을 요약해줘"
                >
                    <span class="example-icon">02</span>

                    <strong>대화 내용 요약</strong>

                    <small>
                        지금까지 진행한 대화를 요약합니다.
                    </small>
                </button>

                <button
                    type="button"
                    class="example-button"
                    data-message="이 대화에 적합한 프로젝트를 추천해줘"
                >
                    <span class="example-icon">03</span>

                    <strong>프로젝트 자동 분류</strong>

                    <small>
                        대화를 분석해 적절한 프로젝트를 추천합니다.
                    </small>
                </button>
            </div>
        </div>
    `;

    connectExampleButtons();
}


function addMessage(
    role,
    text,
    modelName = ""
) {
    removeWelcomeScreen();

    const message =
        document.createElement("article");

    message.className =
        `message ${role}`;

    const messageContent =
        document.createElement("div");

    messageContent.className =
        "message-content";

    if (
        role === "assistant" &&
        modelName
    ) {
        const modelLabel =
            document.createElement("strong");

        modelLabel.className =
            "model-label";

        modelLabel.textContent =
            modelName;

        messageContent.appendChild(
            modelLabel
        );
    }

    const messageText =
        document.createElement("span");

    messageText.textContent = text;

    messageContent.appendChild(
        messageText
    );

    message.appendChild(
        messageContent
    );

    messages.appendChild(message);

    messages.scrollTop =
        messages.scrollHeight;
}


function sendMessage() {
    const text =
        messageInput.value.trim();

    if (!text) {
        return;
    }

    const modelName =
        modelSelect.value;

    addMessage(
        "user",
        text
    );

    messageInput.value = "";
    messageInput.style.height = "34px";
    sendButton.disabled = true;

    window.setTimeout(function () {
        const testResponse =
            `${modelName} API 연결 전 테스트 답변입니다. ` +
            `현재는 화면과 동작만 확인할 수 있습니다.`;

        addMessage(
            "assistant",
            testResponse,
            modelName
        );

        sendButton.disabled = false;
        messageInput.focus();
    }, 500);
}


function connectExampleButtons() {
    const exampleButtons =
        document.querySelectorAll(
            ".example-button"
        );

    exampleButtons.forEach(
        function (button) {
            button.addEventListener(
                "click",
                function () {
                    messageInput.value =
                        button.dataset.message;

                    messageInput.focus();

                    messageInput.dispatchEvent(
                        new Event("input")
                    );
                }
            );
        }
    );
}


chatForm.addEventListener(
    "submit",
    function (event) {
        event.preventDefault();
        sendMessage();
    }
);


messageInput.addEventListener(
    "keydown",
    function (event) {
        if (
            event.key === "Enter" &&
            !event.shiftKey
        ) {
            event.preventDefault();
            sendMessage();
        }
    }
);


messageInput.addEventListener(
    "input",
    function () {
        messageInput.style.height =
            "auto";

        messageInput.style.height =
            `${Math.min(
                messageInput.scrollHeight,
                180
            )}px`;
    }
);


modelSelect.addEventListener(
    "change",
    function () {
        selectedModel.textContent =
            `${modelSelect.value} 사용 중`;
    }
);


newChatButton.addEventListener(
    "click",
    function () {
        createWelcomeScreen();

        messageInput.value = "";
        messageInput.style.height = "34px";
        messageInput.focus();
    }
);


attachButton.addEventListener(
    "click",
    function () {
        alert(
            "파일 첨부 기능은 다음 단계에서 구현합니다."
        );
    }
);


connectExampleButtons();