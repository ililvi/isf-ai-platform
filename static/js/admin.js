(() => {
    'use strict';

    const state = {
        mode: 'direct',
        users: [],
        conversations: [],
        groups: [],
        messageSearchResults: [],
        selectedUserId: null,
        selectedConversationId: null,
        selectedGroupId: null,
        currentConversation: null,
        currentGroup: null,
        currentUser: null,
        userSearchTimer: null,
        conversationSearchTimer: null,
        userRequestId: 0,
        conversationRequestId: 0,
        detailRequestId: 0,
        groupRequestId: 0,
        messageSearchRequestId: 0,
    };

    const el = {
        workspace: document.querySelector('.admin-workspace'),
        usersPanel: document.querySelector('.users-panel'),
        directMode: document.getElementById('adminDirectMode'),
        groupMode: document.getElementById('adminGroupMode'),
        searchMode: document.getElementById('adminSearchMode'),
        userSearch: document.getElementById('userSearch'),
        usersList: document.getElementById('usersList'),
        userCount: document.getElementById('userCount'),
        userListCaption: document.getElementById('userListCaption'),
        conversationHeading: document.getElementById('conversationHeading'),
        conversationCount: document.getElementById('conversationCount'),
        conversationSearch: document.getElementById('conversationSearch'),
        messageSearchOptions: document.getElementById('messageSearchOptions'),
        messageSearchScope: document.getElementById('messageSearchScope'),
        messageSearchButton: document.getElementById('messageSearchButton'),
        messageSearchHint: document.getElementById('messageSearchHint'),
        sortSelect: document.getElementById('sortSelect'),
        modelFilter: document.getElementById('modelFilter'),
        filterRow: document.querySelector('.filter-row'),
        selectedUserStrip: document.getElementById('selectedUserStrip'),
        selectedUserAvatar: document.getElementById('selectedUserAvatar'),
        selectedUserName: document.getElementById('selectedUserName'),
        selectedUserEmail: document.getElementById('selectedUserEmail'),
        selectedUserMeta: document.getElementById('selectedUserMeta'),
        conversationsList: document.getElementById('conversationsList'),
        detailTitle: document.getElementById('detailTitle'),
        detailSubtitle: document.getElementById('detailSubtitle'),
        detailMeta: document.getElementById('detailMeta'),
        messagesArea: document.getElementById('messagesArea'),
        exportButton: document.getElementById('exportButton'),
    };

    const providerNames = {
        gpt: 'GPT', openai: 'GPT',
        claude: 'Claude', anthropic: 'Claude',
        gemini: 'Gemini', google: 'Gemini',
    };

    function escapeHTML(value) {
        return String(value ?? '').replace(/[&<>"']/g, (char) => ({
            '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
        }[char]));
    }

    function parseDate(value) {
        if (!value) return null;
        const date = new Date(value);
        return Number.isNaN(date.getTime()) ? null : date;
    }

    function dateLabel(value) {
        const date = parseDate(value);
        if (!date) return '-';
        return new Intl.DateTimeFormat('ko-KR', {
            year: 'numeric', month: 'short', day: 'numeric'
        }).format(date);
    }

    function dateTimeLabel(value) {
        const date = parseDate(value);
        if (!date) return '';
        return new Intl.DateTimeFormat('ko-KR', {
            year: 'numeric', month: 'long', day: 'numeric',
            hour: '2-digit', minute: '2-digit'
        }).format(date);
    }

    function timeOnlyLabel(value) {
        const date = parseDate(value);
        if (!date) return '';
        return new Intl.DateTimeFormat('ko-KR', {
            hour: '2-digit', minute: '2-digit'
        }).format(date);
    }

    function relativeTime(value) {
        const date = parseDate(value);
        if (!date) return '대화 없음';
        const seconds = Math.max(0, Math.floor((Date.now() - date.getTime()) / 1000));
        if (seconds < 60) return '방금 전';
        const minutes = Math.floor(seconds / 60);
        if (minutes < 60) return `${minutes}분 전`;
        const hours = Math.floor(minutes / 60);
        if (hours < 24) return `${hours}시간 전`;
        const days = Math.floor(hours / 24);
        if (days < 30) return `${days}일 전`;
        return dateLabel(value);
    }

    function providerLabel(provider) {
        const key = String(provider || '').toLowerCase();
        return providerNames[key] || (key ? key.toUpperCase() : 'AI');
    }

    function providerClass(provider) {
        const key = String(provider || '').toLowerCase();
        if (key === 'openai' || key === 'gpt') return 'gpt';
        if (key === 'anthropic' || key === 'claude') return 'claude';
        if (key === 'google' || key === 'gemini') return 'gemini';
        return '';
    }

    async function apiGet(url) {
        const response = await fetch(url, {
            method: 'GET',
            credentials: 'same-origin',
            headers: { 'Accept': 'application/json' },
        });
        const data = await response.json().catch(() => ({}));
        if (!response.ok) {
            if (response.status === 401) {
                window.location.href = '/login';
                throw new Error('로그인이 필요합니다.');
            }
            if (response.status === 403) {
                throw new Error('관리자 권한이 없습니다. 관리자 계정으로 다시 로그인해 주세요.');
            }
            throw new Error(data.message || `요청에 실패했습니다. (${response.status})`);
        }
        return data;
    }

    function renderUsers(users) {
        state.users = users;
        el.userCount.textContent = String(users.length);
        el.userListCaption.textContent = users.length >= 200 ? '최근 200명 표시' : `${users.length}명`;

        if (!users.length) {
            el.usersList.innerHTML = '<div class="empty-state">검색 결과가 없습니다.</div>';
            return;
        }

        el.usersList.innerHTML = users.map((user) => {
            const providers = Object.entries(user.provider_usage || {}).map(([provider, count]) => `
                <span class="provider-chip ${providerClass(provider)}">${escapeHTML(providerLabel(provider))} ${Number(count) || 0}</span>
            `).join('');
            return `
                <button type="button" class="user-row ${Number(user.id) === Number(state.selectedUserId) ? 'selected' : ''}"
                        data-user-id="${escapeHTML(user.id)}" aria-pressed="${Number(user.id) === Number(state.selectedUserId)}">
                    <span class="user-avatar">${escapeHTML((user.username || '?').slice(0, 1))}</span>
                    <span class="user-copy">
                        <strong>${escapeHTML(user.username || '이름 없음')}</strong>
                        <small>가입 ${escapeHTML(dateLabel(user.created_at))} · 대화 ${Number(user.conversation_count || 0)} · 메시지 ${Number(user.message_count || 0)}</small>
                        <span class="provider-list user-provider-list">${providers || '<span class="user-no-provider">AI 사용 기록 없음</span>'}</span>
                    </span>
                    <span class="user-last">${escapeHTML(relativeTime(user.last_activity))}</span>
                </button>
            `;
        }).join('');
    }

    function renderSelectedUser(user) {
        state.currentUser = user;
        el.selectedUserAvatar.textContent = (user?.username || '?').slice(0, 1);
        el.selectedUserName.textContent = user?.username || '사용자를 선택해 주세요';
        el.selectedUserEmail.textContent = user?.email || '왼쪽 목록에서 사용자를 선택해 주세요.';
        if (el.selectedUserMeta) {
            if (user) {
                const usage = Object.entries(user.provider_usage || {})
                    .map(([provider, count]) => `${providerLabel(provider)} ${Number(count) || 0}회`);
                el.selectedUserMeta.textContent =
                    `가입 ${dateTimeLabel(user.created_at) || '-'} · 대화 ${Number(user.conversation_count || 0)}개 · 메시지 ${Number(user.message_count || 0)}개 · AI ${usage.join(', ') || '사용 기록 없음'}`;
            } else {
                el.selectedUserMeta.textContent = '';
            }
        }
        el.conversationHeading.textContent = user ? `${user.username}님의 대화` : '대화 목록';
    }

    function renderConversations(conversations) {
        state.conversations = conversations;
        el.conversationCount.textContent = String(conversations.length);

        if (!conversations.length) {
            el.conversationsList.innerHTML = '<div class="empty-state">조건에 맞는 대화가 없습니다.</div>';
            return;
        }

        el.conversationsList.innerHTML = conversations.map((conversation) => {
            const chips = (conversation.providers || []).map((provider) => `
                <span class="provider-chip ${providerClass(provider)}">${escapeHTML(providerLabel(provider))}</span>
            `).join('');
            return `
                <button type="button" class="conversation-card ${Number(conversation.id) === Number(state.selectedConversationId) ? 'selected' : ''}"
                        data-conversation-id="${escapeHTML(conversation.id)}" aria-pressed="${Number(conversation.id) === Number(state.selectedConversationId)}">
                    <span class="conversation-card-title">${escapeHTML(conversation.title || '새 대화')}</span>
                    <span class="conversation-preview">${escapeHTML(conversation.preview || '메시지가 없습니다.')}</span>
                    <span class="conversation-card-bottom">
                        <span class="provider-list">${chips || '<span class="provider-chip">모델 정보 없음</span>'}</span>
                        <span class="conversation-date">${escapeHTML(dateLabel(conversation.updated_at))}</span>
                    </span>
                    <span class="conversation-card-meta">
                        <span>${Number(conversation.message_count || 0)}개 메시지</span>
                        <span>${escapeHTML(relativeTime(conversation.updated_at))}</span>
                    </span>
                </button>
            `;
        }).join('');
    }

    function renderGroupRooms(groups) {
        state.groups = groups;
        el.conversationCount.textContent = String(groups.length);
        if (!groups.length) {
            el.conversationsList.innerHTML = '<div class="empty-state">그룹 대화가 없습니다.</div>';
            return;
        }
        el.conversationsList.innerHTML = groups.map((group) => {
            const members = (group.members || []).map(escapeHTML).join(', ');
            const models = (group.models || []).map((model) => `
                <span class="provider-chip ${providerClass(model)}">${escapeHTML(providerLabel(model))}</span>
            `).join('');
            return `
                <button type="button" class="conversation-card ${Number(group.id) === Number(state.selectedGroupId) ? 'selected' : ''}"
                        data-group-id="${escapeHTML(group.id)}" aria-pressed="${Number(group.id) === Number(state.selectedGroupId)}">
                    <span class="conversation-card-title">${escapeHTML(group.name || `그룹 대화 ${group.id}`)}</span>
                    <span class="conversation-preview">${escapeHTML(group.preview || '메시지가 없습니다.')}</span>
                    <span class="conversation-card-bottom">
                        <span class="provider-list">${models || '<span class="provider-chip">AI 사용 기록 없음</span>'}</span>
                        <span class="conversation-date">${escapeHTML(dateLabel(group.updated_at))}</span>
                    </span>
                    <span class="conversation-card-meta">
                        <span>${Number(group.member_count || 0)}명 · ${Number(group.message_count || 0)}개 메시지</span>
                        <span>${escapeHTML(relativeTime(group.updated_at))}</span>
                    </span>
                    <span class="conversation-preview">참여자: ${members || '없음'}</span>
                </button>
            `;
        }).join('');
    }

    function renderMessageSearchResults(data) {
        const results = Array.isArray(data.results) ? data.results : [];
        state.messageSearchResults = results;
        el.conversationCount.textContent = String(results.length);
        el.messageSearchHint.textContent = data.notice
            || '키워드와 의미를 함께 검색합니다. 검색 결과를 선택하면 해당 대화를 확인할 수 있습니다.';

        if (!results.length) {
            el.conversationsList.innerHTML = '<div class="empty-state">검색 결과가 없습니다. 다른 표현으로 다시 검색해 보세요.</div>';
            return;
        }

        el.conversationsList.innerHTML = results.map((result, index) => {
            const isGroup = result.kind === 'group';
            const kindLabel = isGroup ? '그룹' : '1:1';
            const matchLabel = result.match_type === 'both'
                ? '키워드 + 의미'
                : result.match_type === 'semantic' ? '의미 유사' : '키워드 일치';
            const ownerLabel = isGroup
                ? (result.sender_name || '참여자')
                : `${result.username || '사용자'}${result.email ? ` · ${result.email}` : ''}`;
            const similarityLabel = result.similarity !== null && result.similarity !== undefined
                && Number.isFinite(Number(result.similarity))
                ? `유사도 ${Number(result.similarity).toFixed(2)}`
                : '';
            return `
                <button type="button" class="conversation-card search-result-card"
                        data-search-result-index="${index}">
                    <span class="conversation-card-title">${escapeHTML(result.title || (isGroup ? `그룹 대화 ${result.group_id}` : '새 대화'))}</span>
                    <span class="search-result-byline">${escapeHTML(ownerLabel)} · ${kindLabel}</span>
                    <span class="conversation-preview">${escapeHTML(result.match_text || '일치한 메시지 내용이 없습니다.')}</span>
                    <span class="conversation-card-bottom">
                        <span class="search-result-tags">
                            <span class="search-result-tag ${isGroup ? 'group' : 'direct'}">${kindLabel}</span>
                            <span class="search-result-tag match">${matchLabel}</span>
                        </span>
                        <span class="conversation-date">${escapeHTML(dateTimeLabel(result.created_at) || '')}</span>
                    </span>
                    <span class="conversation-card-meta">
                        <span>${escapeHTML(similarityLabel)}</span>
                        <span>대화 내용 보기</span>
                    </span>
                </button>
            `;
        }).join('');
    }

    function renderGroupDetail(data) {
        const group = data.group || {};
        const participants = Array.isArray(data.participants) ? data.participants : [];
        const messages = Array.isArray(data.messages) ? data.messages : [];
        state.currentGroup = data;
        el.detailTitle.textContent = group.name || `그룹 대화 ${group.id || ''}`;
        el.detailSubtitle.textContent = participants.map((person) => person.username).join(', ') || '참여자 없음';
        el.detailMeta.hidden = false;
        const models = [...new Set(messages.map((message) => message.model_name).filter(Boolean))];
        el.detailMeta.innerHTML = `
            <span class="meta-chip">그룹 생성 ${escapeHTML(dateTimeLabel(group.created_at) || '-')}</span>
            <span class="meta-chip">최근 업데이트 ${escapeHTML(dateTimeLabel(group.updated_at) || '-')}</span>
            <span class="meta-chip">참여자 ${participants.length}명</span>
            <span class="meta-chip">메시지 ${Number(group.message_count || messages.length)}개${group.shown_message_count < group.message_count ? ` · ${group.shown_message_count}개 표시` : ''}</span>
            ${models.map((model) => `<span class="meta-chip">${escapeHTML(model)}</span>`).join('')}
        `;
        if (!messages.length) {
            el.messagesArea.innerHTML = '<div class="detail-empty"><div class="empty-icon">▤</div><strong>저장된 메시지가 없습니다.</strong><span>이 그룹에는 아직 메시지가 없습니다.</span></div>';
            el.exportButton.disabled = false;
            return;
        }
        let previousDate = '';
        el.messagesArea.innerHTML = messages.map((message) => {
            const created = parseDate(message.created_at);
            const day = created ? created.toLocaleDateString('ko-KR', {
                year: 'numeric', month: 'long', day: 'numeric'
            }) : '날짜 정보 없음';
            const divider = day !== previousDate ? `<div class="date-divider"><span>${escapeHTML(day)}</span></div>` : '';
            previousDate = day;
            const ai = message.sender_type === 'ai';
            const role = ai ? 'assistant' : 'user';
            const author = ai ? 'AI' : (message.sender_name || '사용자');
            const model = message.model_name ? `<span class="author-model">${escapeHTML(message.model_name)}</span>` : '';
            const attachmentHtml = (message.attachments || []).map((attachment) => {
                const id = Number(attachment.id);
                if (!Number.isSafeInteger(id) || id <= 0) return '';
                return `<a class="attachment-note" href="/api/admin/group-attachments/${encodeURIComponent(id)}" target="_blank" rel="noopener noreferrer">▧ ${escapeHTML(attachment.name || '첨부파일')}</a>`;
            }).join('');
            return `${divider}
                <article class="message-row ${role}" data-message-id="${escapeHTML(message.id)}">
                    <div class="message-author"><span>${escapeHTML(author)}</span>${model}</div>
                    <div class="message-bubble">${escapeHTML(message.content || '')}</div>
                    ${attachmentHtml}
                    <time class="message-time">${escapeHTML(timeOnlyLabel(message.created_at))}</time>
                </article>`;
        }).join('');
        el.exportButton.disabled = false;
        el.messagesArea.scrollTop = el.messagesArea.scrollHeight;
    }

    function renderMessages(data) {
        const messages = Array.isArray(data.messages) ? data.messages.filter((message) =>
            message && typeof message === 'object' && ['user', 'assistant'].includes(message.role)
        ) : [];
        const conversation = data.conversation || {};
        const user = data.user || {};
        state.currentConversation = data;

        el.detailTitle.textContent = conversation.title || '새 대화';
        el.detailSubtitle.textContent = `${user.username || '사용자'} · ${user.email || ''}`;
        el.detailMeta.hidden = false;
        const providers = (conversation.providers || []).map((provider) =>
            `<span class="meta-chip">${escapeHTML(providerLabel(provider))}</span>`
        ).join('');
        el.detailMeta.innerHTML = `
            <span class="meta-chip">대화 생성 ${escapeHTML(dateTimeLabel(conversation.created_at) || '-')}</span>
            <span class="meta-chip">회원 가입 ${escapeHTML(dateTimeLabel(user.created_at) || '-')}</span>
            <span class="meta-chip">최근 업데이트 ${escapeHTML(dateTimeLabel(conversation.updated_at) || '-')}</span>
            <span class="meta-chip">${messages.length}개 메시지</span>
            ${providers}
            ${Object.entries(conversation.provider_usage || {}).map(([provider, count]) => `<span class="meta-chip">${escapeHTML(providerLabel(provider))} 응답 ${Number(count) || 0}회</span>`).join('')}
        `;

        if (!messages.length) {
            el.messagesArea.innerHTML = '<div class="detail-empty"><div class="empty-icon">▤</div><strong>저장된 메시지가 없습니다.</strong><span>이 대화에는 아직 메시지가 없습니다.</span></div>';
            el.exportButton.disabled = false;
            return;
        }

        const parts = [];
        let previousDate = '';
        messages.forEach((message, messageIndex) => {
            if (!message || typeof message !== 'object') return;
            const created = parseDate(message.created_at);
            const day = created ? created.toLocaleDateString('ko-KR', {
                year: 'numeric', month: 'long', day: 'numeric'
            }) : '날짜 정보 없음';
            if (day !== previousDate) {
                parts.push(`<div class="date-divider"><span>${escapeHTML(day)}</span></div>`);
                previousDate = day;
            }

            const role = message.role === 'user' ? 'user' : 'assistant';
            const author = role === 'user' ? (user.username || '사용자') : 'AI 응답';
            const provider = message.provider ? providerLabel(message.provider) : '';
            const model = message.model ? ` · ${message.model}` : '';
            const content = typeof message.content === 'string'
                ? message.content
                : (message.content == null ? '' : JSON.stringify(message.content, null, 2));
            const attachmentName = message.attachment?.name || message.attachment_name;
            const assetNames = Array.isArray(message.assets)
                ? message.assets.map((asset) => asset?.title).filter(Boolean)
                : [];
            const attachmentHtml = [attachmentName, ...assetNames].filter(Boolean).map((name) =>
                `<span class="attachment-note">▧ ${escapeHTML(name)}</span>`
            ).join('');

            parts.push(`
                <article class="message-row ${role}" data-message-index="${messageIndex}">
                    <div class="message-author">
                        <span>${escapeHTML(author)}</span>
                        ${provider ? `<span class="author-model">${escapeHTML(provider + model)}</span>` : ''}
                    </div>
                    <div class="message-bubble">${escapeHTML(content)}</div>
                    ${attachmentHtml}
                    <time class="message-time">${escapeHTML(timeOnlyLabel(message.created_at))}</time>
                </article>
            `);
        });

        el.messagesArea.innerHTML = parts.join('');
        el.exportButton.disabled = false;
        el.messagesArea.scrollTop = el.messagesArea.scrollHeight;
    }

    function showDetailEmpty(message, isError = false) {
        state.currentConversation = null;
        state.currentGroup = null;
        el.detailTitle.textContent = '대화를 선택해 주세요';
        el.detailSubtitle.textContent = '선택한 대화의 전체 메시지가 여기에 표시됩니다.';
        el.detailMeta.hidden = true;
        el.exportButton.disabled = true;
        el.messagesArea.innerHTML = `
            <div class="detail-empty ${isError ? 'error-text' : ''}">
                <div class="empty-icon">▤</div>
                <strong>${escapeHTML(message)}</strong>
                <span>가운데 대화 목록에서 확인할 대화를 선택해 주세요.</span>
            </div>
        `;
    }

    async function loadUsers({ preserveSelection = true } = {}) {
        const requestId = ++state.userRequestId;
        const search = el.userSearch.value.trim();
        el.usersList.innerHTML = '<div class="loading-state"><span class="spinner"></span> 사용자를 불러오는 중입니다.</div>';

        try {
            const data = await apiGet(`/api/admin/users?q=${encodeURIComponent(search)}`);
            if (requestId !== state.userRequestId || state.mode !== 'direct') return;
            const users = Array.isArray(data.users) ? data.users : [];
            const previousId = preserveSelection ? state.selectedUserId : null;
            renderUsers(users);

            const current = users.find((user) => Number(user.id) === Number(previousId)) || users[0];
            if (current) {
                await selectUser(current.id, { resetConversation: !current || Number(current.id) !== Number(previousId) });
            } else {
                state.selectedUserId = null;
                state.selectedConversationId = null;
                renderSelectedUser(null);
                renderConversations([]);
                showDetailEmpty('사용자를 찾을 수 없습니다.');
            }
        } catch (error) {
            if (requestId !== state.userRequestId || state.mode !== 'direct') return;
            el.usersList.innerHTML = `<div class="empty-state error-text">${escapeHTML(error.message)}</div>`;
            el.userListCaption.textContent = '조회 실패';
        }
    }

    function setMode(mode) {
        const previousMode = state.mode;
        state.mode = mode === 'groups' || mode === 'search' ? mode : 'direct';
        if (previousMode !== state.mode) {
            window.clearTimeout(state.conversationSearchTimer);
            state.detailRequestId += 1;
            state.conversationRequestId += 1;
            state.groupRequestId += 1;
            state.messageSearchRequestId += 1;
            el.messageSearchButton.disabled = false;
        }
        const groups = state.mode === 'groups';
        const search = state.mode === 'search';
        el.workspace?.classList.toggle('group-mode', groups || search);
        el.usersPanel?.classList.toggle('is-hidden', groups || search);
        el.filterRow?.classList.toggle('is-hidden', groups || search);
        el.selectedUserStrip?.classList.toggle('is-hidden', groups || search);
        el.groupMode?.classList.toggle('active', groups);
        el.searchMode?.classList.toggle('active', search);
        el.directMode?.classList.toggle('active', !groups && !search);
        el.directMode?.setAttribute('aria-selected', String(!groups && !search));
        el.groupMode?.setAttribute('aria-selected', String(groups));
        el.searchMode?.setAttribute('aria-selected', String(search));
        el.messageSearchOptions.hidden = !search;
        el.messageSearchHint.hidden = !search;
        el.conversationSearch.placeholder = search
            ? '메시지 내용 검색'
            : groups ? '그룹 이름 또는 참여자 검색' : '대화 제목 검색';

        if (search) {
            if (previousMode !== 'search') {
                el.conversationSearch.value = '';
                state.messageSearchResults = [];
                el.conversationCount.textContent = '0';
                el.conversationsList.innerHTML = '<div class="empty-state">검색어를 입력하고 검색을 눌러 주세요.</div>';
                showDetailEmpty('검색 결과를 선택하면 대화 내용을 확인할 수 있습니다.');
            }
            document.querySelector('.conversation-heading .eyebrow').textContent = 'MESSAGE SEARCH';
            el.conversationHeading.textContent = '메시지 검색 결과';
            el.userListCaption.textContent = '의미 + 키워드';
            return;
        }

        if (previousMode === 'search') el.conversationSearch.value = '';
        if (groups) {
            document.querySelector('.conversation-heading .eyebrow').textContent = 'GROUP CHATS';
            el.conversationHeading.textContent = '그룹 대화 목록';
            el.userListCaption.textContent = '그룹 대화';
            void loadGroups({ autoSelect: true });
        } else {
            document.querySelector('.conversation-heading .eyebrow').textContent = 'CONVERSATIONS';
            el.conversationHeading.textContent = state.currentUser
                ? `${state.currentUser.username}님의 대화` : '대화 목록';
            if (state.users.length) {
                void loadUsers({ preserveSelection: true });
            } else {
                void loadUsers({ preserveSelection: false });
            }
        }
    }

    async function loadGroups({ autoSelect = true } = {}) {
        const requestId = ++state.groupRequestId;
        const search = el.conversationSearch.value.trim();
        el.conversationsList.innerHTML = '<div class="loading-state"><span class="spinner"></span> 그룹 대화를 불러오는 중입니다.</div>';
        try {
            const data = await apiGet(`/api/admin/groups?q=${encodeURIComponent(search)}`);
            if (requestId !== state.groupRequestId || state.mode !== 'groups') return;
            const groups = Array.isArray(data.groups) ? data.groups : [];
            renderGroupRooms(groups);
            const selected = groups.find((group) => Number(group.id) === Number(state.selectedGroupId));
            const target = selected || (autoSelect ? groups[0] : null);
            if (target) {
                await selectGroup(target.id);
            } else {
                state.selectedGroupId = null;
                state.currentGroup = null;
                showDetailEmpty(groups.length ? '그룹 대화를 선택해 주세요.' : '그룹 대화 내역이 없습니다.');
            }
        } catch (error) {
            if (requestId !== state.groupRequestId) return;
            el.conversationsList.innerHTML = `<div class="empty-state error-text">${escapeHTML(error.message)}</div>`;
        }
    }

    async function loadMessageSearch() {
        if (el.messageSearchButton.disabled) return;
        const query = el.conversationSearch.value.trim();
        const requestId = ++state.messageSearchRequestId;
        if (query.length < 2) {
            el.conversationCount.textContent = '0';
            el.conversationsList.innerHTML = '<div class="empty-state">검색어를 두 글자 이상 입력해 주세요.</div>';
            return;
        }

        el.messageSearchButton.disabled = true;
        el.conversationsList.innerHTML = '<div class="loading-state"><span class="spinner"></span> 키워드와 의미를 검색하는 중입니다.</div>';
        el.conversationCount.textContent = '…';
        try {
            const params = new URLSearchParams({
                q: query,
                scope: el.messageSearchScope.value,
            });
            const data = await apiGet(`/api/admin/search/messages?${params}`);
            if (requestId !== state.messageSearchRequestId || state.mode !== 'search') return;
            renderMessageSearchResults(data);
        } catch (error) {
            if (requestId !== state.messageSearchRequestId || state.mode !== 'search') return;
            el.conversationCount.textContent = '0';
            el.conversationsList.innerHTML = `<div class="empty-state error-text">${escapeHTML(error.message)}</div>`;
        } finally {
            if (requestId === state.messageSearchRequestId) {
                el.messageSearchButton.disabled = false;
            }
        }
    }

    async function openMessageSearchResult(index) {
        const result = state.messageSearchResults[index];
        if (!result) return;
        const requestId = ++state.detailRequestId;
        state.currentConversation = null;
        state.currentGroup = null;
        el.detailTitle.textContent = '대화를 불러오는 중입니다.';
        el.detailSubtitle.textContent = '';
        el.detailMeta.hidden = true;
        el.exportButton.disabled = true;
        el.messagesArea.innerHTML = '<div class="loading-state"><span class="spinner"></span> 검색된 대화를 불러오는 중입니다.</div>';

        try {
            const isGroup = result.kind === 'group';
            const url = isGroup
                ? `/api/admin/groups/${Number(result.group_id)}?focus_message_id=${encodeURIComponent(result.message_id)}`
                : `/api/admin/conversations/${Number(result.conversation_id)}`;
            const data = await apiGet(url);
            if (requestId !== state.detailRequestId || state.mode !== 'search') return;

            if (isGroup) {
                renderGroupDetail(data);
                const messageId = Number(result.message_id);
                const row = Number.isSafeInteger(messageId)
                    ? el.messagesArea.querySelector(`[data-message-id="${messageId}"]`)
                    : null;
                focusSearchHit(row);
                if (!row && result.message_id) {
                    el.detailSubtitle.textContent += ' · 일치한 메시지는 현재 표시된 범위 밖에 있습니다.';
                }
            } else {
                renderMessages(data);
                focusDirectSearchHit(result, data);
            }
            el.detailSubtitle.textContent += ' · 메시지 검색 결과';
        } catch (error) {
            if (requestId !== state.detailRequestId || state.mode !== 'search') return;
            showDetailEmpty(error.message, true);
        }
    }

    function focusSearchHit(row) {
        if (!row) return;
        row.classList.add('search-hit-highlight');
        row.scrollIntoView({ block: 'center', behavior: 'smooth' });
    }

    function focusDirectSearchHit(result, data) {
        const matchText = normalizeSearchText(result.match_context || result.match_text);
        const messages = Array.isArray(data.messages) ? data.messages.filter((message) =>
            message && typeof message === 'object' && ['user', 'assistant'].includes(message.role)
        ) : [];
        let bestIndex = -1;
        let bestLength = 0;
        messages.forEach((message, index) => {
            const content = typeof message.content === 'string'
                ? message.content
                : (message.content == null ? '' : JSON.stringify(message.content));
            [content, message.attachment_text].forEach((candidate) => {
                const normalized = normalizeSearchText(candidate);
                if (normalized.length >= 8 && normalized.length > bestLength && matchText.includes(normalized)) {
                    bestIndex = index;
                    bestLength = normalized.length;
                }
            });
        });
        if (bestIndex >= 0) {
            focusSearchHit(el.messagesArea.querySelector(`[data-message-index="${bestIndex}"]`));
        }
    }

    function normalizeSearchText(value) {
        return String(value || '').replace(/\s+/g, ' ').trim().toLocaleLowerCase('ko-KR');
    }

    async function selectGroup(groupId) {
        const numericId = Number(groupId);
        state.selectedGroupId = numericId;
        renderGroupRooms(state.groups);
        const requestId = ++state.detailRequestId;
        el.messagesArea.innerHTML = '<div class="loading-state"><span class="spinner"></span> 그룹 메시지를 불러오는 중입니다.</div>';
        el.detailTitle.textContent = '그룹 대화를 불러오는 중입니다.';
        el.detailSubtitle.textContent = '';
        el.detailMeta.hidden = true;
        el.exportButton.disabled = true;
        try {
            const data = await apiGet(`/api/admin/groups/${numericId}`);
            if (requestId !== state.detailRequestId || state.mode !== 'groups') return;
            renderGroupDetail(data);
        } catch (error) {
            if (requestId !== state.detailRequestId) return;
            showDetailEmpty(error.message, true);
        }
    }

    async function selectUser(userId, options = {}) {
        const resetConversation = options.resetConversation !== false;
        const numericId = Number(userId);
        const changed = Number(state.selectedUserId) !== numericId;
        state.selectedUserId = numericId;
        if (changed || resetConversation) state.selectedConversationId = null;
        const user = state.users.find((item) => Number(item.id) === numericId);
        renderUsers(state.users);
        renderSelectedUser(user || null);
        await loadConversations({ autoSelect: changed || resetConversation });
    }

    async function loadConversations({ autoSelect = true } = {}) {
        if (!state.selectedUserId) return;
        const requestId = ++state.conversationRequestId;
        const params = new URLSearchParams({
            q: el.conversationSearch.value.trim(),
            sort: el.sortSelect.value,
            provider: el.modelFilter.value,
        });
        el.conversationsList.innerHTML = '<div class="loading-state"><span class="spinner"></span> 대화를 불러오는 중입니다.</div>';

        try {
            const data = await apiGet(`/api/admin/users/${state.selectedUserId}/conversations?${params}`);
            if (requestId !== state.conversationRequestId || state.mode !== 'direct') return;
            const conversations = Array.isArray(data.conversations) ? data.conversations : [];
            renderConversations(conversations);

            const selected = conversations.find((item) => Number(item.id) === Number(state.selectedConversationId));
            const target = selected || (autoSelect ? conversations[0] : null);
            if (target) {
                await selectConversation(target.id);
            } else if (!conversations.length) {
                state.selectedConversationId = null;
                showDetailEmpty('대화 내역이 없습니다.');
            } else if (!selected) {
                state.selectedConversationId = null;
                showDetailEmpty('대화를 선택해 주세요.');
            }
        } catch (error) {
            if (requestId !== state.conversationRequestId || state.mode !== 'direct') return;
            el.conversationsList.innerHTML = `<div class="empty-state error-text">${escapeHTML(error.message)}</div>`;
        }
    }

    async function selectConversation(conversationId) {
        const numericId = Number(conversationId);
        state.selectedConversationId = numericId;
        state.currentGroup = null;
        renderConversations(state.conversations);
        const requestId = ++state.detailRequestId;
        el.messagesArea.innerHTML = '<div class="loading-state"><span class="spinner"></span> 메시지를 불러오는 중입니다.</div>';
        el.detailTitle.textContent = '대화를 불러오는 중입니다.';
        el.detailSubtitle.textContent = '';
        el.detailMeta.hidden = true;
        el.exportButton.disabled = true;

        try {
            const data = await apiGet(`/api/admin/conversations/${numericId}`);
            if (requestId !== state.detailRequestId || state.mode !== 'direct') return;
            renderMessages(data);
        } catch (error) {
            if (requestId !== state.detailRequestId || state.mode !== 'direct') return;
            showDetailEmpty(error.message, true);
        }
    }

    function exportConversation() {
        const data = state.currentConversation;
        if ((state.mode === 'groups' || state.mode === 'search') && state.currentGroup?.group) {
            const groupData = state.currentGroup;
            const group = groupData.group;
            const participants = Array.isArray(groupData.participants) ? groupData.participants : [];
            const lines = [
                'ISF AI 그룹 대화 내역',
                `그룹: ${group.name || ''}`,
                `참여자: ${participants.map((person) => `${person.username} (${person.email})`).join(', ')}`,
                `생성: ${dateTimeLabel(group.created_at)}`,
                `최근 업데이트: ${dateTimeLabel(group.updated_at)}`,
                '',
            ];
            (Array.isArray(groupData.messages) ? groupData.messages : []).forEach((message) => {
                const author = message.sender_type === 'ai' ? 'AI' : (message.sender_name || '사용자');
                const model = message.model_name ? ` (${message.model_name})` : '';
                lines.push(`[${dateTimeLabel(message.created_at)}] ${author}${model}`);
                lines.push(message.content || '');
                (message.attachments || []).forEach((attachment) => lines.push(`첨부파일: ${attachment.name || ''}`));
                lines.push('');
            });
            const blob = new Blob(['\ufeff', lines.join('\n')], { type: 'text/plain;charset=utf-8' });
            const url = URL.createObjectURL(blob);
            const anchor = document.createElement('a');
            const safeName = String(group.name || `group_${group.id}`)
                .replace(/[\\/:*?"<>|\u0000-\u001f]/g, '_').slice(0, 60);
            anchor.href = url;
            anchor.download = `ISF_AI_Group_${safeName || group.id}.txt`;
            document.body.appendChild(anchor);
            anchor.click();
            anchor.remove();
            URL.revokeObjectURL(url);
            return;
        }
        if (!data?.conversation) return;
        const conversation = data.conversation;
        const user = data.user || {};
        const lines = [
            `ISF AI 대화 내역`,
            `사용자: ${user.username || ''} (${user.email || ''})`,
            `제목: ${conversation.title || '새 대화'}`,
            `생성: ${dateTimeLabel(conversation.created_at)}`,
            `최근 업데이트: ${dateTimeLabel(conversation.updated_at)}`,
            '',
        ];

        (Array.isArray(data.messages) ? data.messages : []).forEach((message) => {
            const role = message?.role === 'user' ? (user.username || '사용자') : 'AI';
            const provider = message?.provider ? ` (${providerLabel(message.provider)}${message.model ? ` / ${message.model}` : ''})` : '';
            const content = typeof message?.content === 'string'
                ? message.content
                : JSON.stringify(message?.content ?? '', null, 2);
            lines.push(`[${dateTimeLabel(message?.created_at)}] ${role}${provider}`);
            lines.push(content);
            if (message?.attachment?.name || message?.attachment_name) {
                lines.push(`첨부파일: ${message.attachment?.name || message.attachment_name}`);
            }
            lines.push('');
        });

        const blob = new Blob(['\ufeff', lines.join('\n')], { type: 'text/plain;charset=utf-8' });
        const url = URL.createObjectURL(blob);
        const anchor = document.createElement('a');
        const safeName = String(conversation.title || 'conversation')
            .replace(/[\\/:*?"<>|\u0000-\u001f]/g, '_').slice(0, 60);
        anchor.href = url;
        anchor.download = `ISF_AI_${safeName || 'conversation'}.txt`;
        document.body.appendChild(anchor);
        anchor.click();
        anchor.remove();
        URL.revokeObjectURL(url);
    }

    el.usersList.addEventListener('click', (event) => {
        const button = event.target.closest('[data-user-id]');
        if (button) selectUser(button.dataset.userId);
    });

    el.conversationsList.addEventListener('click', (event) => {
        const searchButton = event.target.closest('[data-search-result-index]');
        if (searchButton && state.mode === 'search') {
            void openMessageSearchResult(Number(searchButton.dataset.searchResultIndex));
            return;
        }
        const groupButton = event.target.closest('[data-group-id]');
        if (groupButton && state.mode === 'groups') {
            selectGroup(groupButton.dataset.groupId);
            return;
        }
        const button = event.target.closest('[data-conversation-id]');
        if (button) selectConversation(button.dataset.conversationId);
    });

    el.directMode?.addEventListener('click', () => setMode('direct'));
    el.groupMode?.addEventListener('click', () => setMode('groups'));
    el.searchMode?.addEventListener('click', () => setMode('search'));
    el.messageSearchButton?.addEventListener('click', () => void loadMessageSearch());

    el.userSearch.addEventListener('input', () => {
        window.clearTimeout(state.userSearchTimer);
        state.userSearchTimer = window.setTimeout(() => loadUsers({ preserveSelection: true }), 220);
    });

    el.conversationSearch.addEventListener('input', () => {
        if (state.mode === 'search') return;
        window.clearTimeout(state.conversationSearchTimer);
        state.conversationSearchTimer = window.setTimeout(() => {
            if (state.mode === 'groups') loadGroups({ autoSelect: true });
            else loadConversations({ autoSelect: true });
        }, 220);
    });

    el.conversationSearch.addEventListener('keydown', (event) => {
        if (state.mode === 'search' && event.key === 'Enter') {
            event.preventDefault();
            void loadMessageSearch();
        }
    });

    el.sortSelect.addEventListener('change', () => loadConversations({ autoSelect: true }));
    el.modelFilter.addEventListener('change', () => loadConversations({ autoSelect: true }));
    el.exportButton.addEventListener('click', exportConversation);

    document.addEventListener('keydown', (event) => {
        const target = event.target;
        const editing = target && ['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName);
        if (event.key === '/' && !editing) {
            event.preventDefault();
            if (state.mode === 'groups' || state.mode === 'search') el.conversationSearch.focus();
            else el.userSearch.focus();
        }
        if (event.key === 'Escape' && target === el.userSearch) {
            el.userSearch.value = '';
            loadUsers({ preserveSelection: false });
        }
    });

    loadUsers({ preserveSelection: false });
})();
