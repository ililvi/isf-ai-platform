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


let isSending = false;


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
            <div class="welcome-logo">
                ISF
            </div>

            <h1>
                무엇을 도와드릴까요?
            </h1>

            <p>
                사용할 AI 모델을 선택하고
                질문을 입력해 주세요.
            </p>

            <div class="example-grid">
                <button
                    type="button"
                    class="example-button"
                    data-message="이 프로젝트의 핵심 기능을 정리해줘"
                >
                    <span class="example-icon">
                        01
                    </span>

                    <strong>
                        프로젝트 기능 정리
                    </strong>

                    <small>
                        현재 프로젝트의 핵심 기능을
                        정리합니다.
                    </small>
                </button>

                <button
                    type="button"
                    class="example-button"
                    data-message="현재 대화 내용을 요약해줘"
                >
                    <span class="example-icon">
                        02
                    </span>

                    <strong>
                        대화 내용 요약
                    </strong>

                    <small>
                        지금까지 진행한 대화를
                        요약합니다.
                    </small>
                </button>

                <button
                    type="button"
                    class="example-button"
                    data-message="이 대화에 적합한 프로젝트를 추천해줘"
                >
                    <span class="example-icon">
                        03
                    </span>

                    <strong>
                        프로젝트 자동 분류
                    </strong>

                    <small>
                        대화를 분석해 적절한 프로젝트를
                        추천합니다.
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

    /* 답변 내용을 먼저 표시 */
    const messageText =
        document.createElement("span");

    messageText.className =
        "message-text";

    messageText.textContent =
        text;

    messageContent.appendChild(
        messageText
    );

    /* 모델 이름을 답변 아래에 표시 */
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

    message.appendChild(
        messageContent
    );

    messages.appendChild(
        message
    );

    messages.scrollTop =
        messages.scrollHeight;
}

/* 생각 중 표시 생성 */
function addThinkingIndicator() {
    removeWelcomeScreen();

    const existingIndicator =
        document.getElementById(
            "thinkingMessage"
        );

    if (existingIndicator) {
        existingIndicator.remove();
    }

    const message =
        document.createElement("article");

    message.className =
        "message assistant thinking-message";

    message.id =
        "thinkingMessage";

    message.setAttribute(
        "role",
        "status"
    );

    message.setAttribute(
        "aria-label",
        "AI가 답변을 생성하고 있습니다."
    );

    const messageContent =
        document.createElement("div");

    messageContent.className =
        "message-content";

    const thinkingBubble =
        document.createElement("div");

    thinkingBubble.className =
        "thinking-bubble";

    const thinkingDots =
        document.createElement("span");

    thinkingDots.className =
        "thinking-dots";

    for (let index = 0; index < 3; index += 1) {
        const dot =
            document.createElement("span");

        thinkingDots.appendChild(dot);
    }

    thinkingBubble.appendChild(
        thinkingDots
    );

    messageContent.appendChild(
        thinkingBubble
    );

    message.appendChild(
        messageContent
    );

    messages.appendChild(
        message
    );

    messages.scrollTop =
        messages.scrollHeight;

    return message;
}


/* 생각 중 표시 제거 */
function removeThinkingIndicator(
    indicator
) {
    if (indicator && indicator.isConnected) {
        indicator.remove();
    }
}


function updateSendButton() {
    const isEmpty =
        messageInput.value.trim() === "";

    sendButton.disabled =
        isEmpty || isSending;
}


function updateSelectedModelText() {
    const selectedOption =
        modelSelect.options[
            modelSelect.selectedIndex
        ];

    selectedModel.textContent =
        `${selectedOption.textContent.trim()} 사용 중`;
}


async function sendMessage() {
    const text =
        messageInput.value.trim();

    if (!text || isSending) {
        return;
    }

    const provider =
        modelSelect.value;

    addMessage(
        "user",
        text
    );

    messageInput.value = "";
    messageInput.style.height = "34px";

    isSending = true;
    updateSendButton();

    /* API 요청 직전에 표시 */
    const thinkingIndicator =
        addThinkingIndicator();

    try {
        const response =
            await fetch(
                "/api/chat",
                {
                    method: "POST",

                    headers: {
                        "Content-Type":
                            "application/json"
                    },

                    body: JSON.stringify({
                        message: text,
                        provider: provider
                    })
                }
            );

        const data =
            await response.json();

        if (!response.ok) {
            throw new Error(
                data.error ||
                "API 요청에 실패했습니다."
            );
        }

        /* 답변을 표시하기 전에 제거 */
        removeThinkingIndicator(
            thinkingIndicator
        );

        addMessage(
            "assistant",
            data.answer,
            provider
        );
    } catch (error) {
        console.error(
            "채팅 오류:",
            error
        );

        removeThinkingIndicator(
            thinkingIndicator
        );

        addMessage(
            "assistant",
            error.message ||
            "응답을 불러오지 못했습니다.",
            "오류"
        );
    } finally {
        /* 오류가 생겨도 반드시 제거 */
        removeThinkingIndicator(
            thinkingIndicator
        );

        isSending = false;
        updateSendButton();
        messageInput.focus();
    }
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

                    messageInput.dispatchEvent(
                        new Event("input")
                    );

                    messageInput.focus();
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

        updateSendButton();
    }
);


modelSelect.addEventListener(
    "change",
    function () {
        updateSelectedModelText();
    }
);


newChatButton.addEventListener(
    "click",
    function () {
        if (isSending) {
            return;
        }

        createWelcomeScreen();

        messageInput.value = "";
        messageInput.style.height = "34px";

        updateSendButton();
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
updateSelectedModelText();
updateSendButton();