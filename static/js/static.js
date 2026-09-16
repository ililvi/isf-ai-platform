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
        <div
            class="welcome"
            id="welcome"
        >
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

    messageText.textContent =
        text;

    messageContent.appendChild(
        messageText
    );

    message.appendChild(
        messageContent
    );

    messages.appendChild(
        message
    );

    messages.scrollTop =
        messages.scrollHeight;
}


function updateSendButton() {
    const isEmpty =
        messageInput.value.trim() === "";

    sendButton.disabled =
        isEmpty || isSending;
}


async function sendMessage() {
    const text =
        messageInput.value.trim();

    if (!text || isSending) {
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

    isSending = true;
    updateSendButton();

    try {
        const response = await fetch(
            "/api/chat",
            {
                method: "POST",

                headers: {
                    "Content-Type":
                        "application/json"
                },

                body: JSON.stringify({
                    message: text,
                    provider: modelName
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

        addMessage(
            "assistant",
            data.answer,
            `${data.provider} · ${data.model}`
        );

    } catch (error) {
        console.error(
            "채팅 오류:",
            error
        );

        addMessage(
            "assistant",
            error.message ||
                "응답을 불러오지 못했습니다.",
            "오류"
        );

    } finally {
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
        selectedModel.textContent =
            `${modelSelect.value} 사용 중`;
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
updateSendButton();