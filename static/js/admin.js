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
                        <small>${escapeHTML(user.email || '')}</small>
<small>개인 대화 ${Number(user.conversation_count || 0)}개</small>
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
            const kindLabel = result.kind === 'user' ? '사용자' : isGroup ? '그룹' : '1:1';
            const matchLabel = result.match_type === 'user' ? '사용자 일치' : result.match_type === 'title' ? '제목 일치' : result.match_type === 'user_chat' ? '사용자 대화' : result.match_type === 'group_info' ? '그룹 정보 일치' : result.match_type === 'both'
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
        el.detailSubtitle.textContent = '';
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

            const current = users.find((user) => Number(user.id) === Number(previousId));
            if (current) {
                await selectUser(current.id, { resetConversation: !current || Number(current.id) !== Number(previousId) });
            } else {
                state.selectedUserId = null;
                state.selectedConversationId = null;
                renderSelectedUser(null);
                renderConversations([]);
                showDetailEmpty('사용자를 선택해 주세요.');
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
            ? '사용자, 대화 제목, 메시지 검색'
            : groups ? '그룹 이름 또는 참여자 검색' : '대화 제목 검색';

        if (search) {
            if (previousMode !== 'search') {
                el.conversationSearch.value = '';
                state.messageSearchResults = [];
                el.conversationCount.textContent = '0';
                el.conversationsList.innerHTML = '<div class="empty-state"></div>';
                showDetailEmpty('검색 결과를 선택하면 대화 내용을 확인할 수 있습니다.');
            }
            document.querySelector('.conversation-heading .eyebrow').textContent = 'UNIFIED SEARCH';
            el.conversationHeading.textContent = '통합 검색 결과';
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
            const target = selected;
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
        const scope = el.messageSearchScope.value;
        const requestId = ++state.messageSearchRequestId;

        if (query.length < 2) {
            state.messageSearchResults = [];
            el.conversationCount.textContent = '0';
            el.conversationsList.innerHTML =
                '<div class="empty-state">검색어를 두 글자 이상 입력해 주세요.</div>';
            return;
        }

        el.messageSearchButton.disabled = true;
        el.conversationCount.textContent = '…';
        el.conversationsList.innerHTML =
            '<div class="loading-state"><span class="spinner"></span> 통합 검색 중입니다.</div>';

        const errors = [];

        async function safeGet(url, label) {
            try {
                return await apiGet(url);
            } catch (error) {
                errors.push(label);
                return {};
            }
        }

        try {
            const q = encodeURIComponent(query);

            const [messageData, userData, groupData] =
                await Promise.all([
                    safeGet(
                        `/api/admin/search/messages?q=${q}&scope=${encodeURIComponent(scope)}`,
                        '메시지 검색'
                    ),
                    scope !== 'groups'
                        ? safeGet('/api/admin/users?q=', '사용자 조회')
                        : Promise.resolve({users: []}),
                    scope !== 'direct'
                        ? safeGet(`/api/admin/groups?q=${q}`, '그룹 검색')
                        : Promise.resolve({groups: []})
                ]);

            const users = userData.users || [];
            const results = [...(messageData.results || [])];
            const keyword = query.toLowerCase();

            const seen = new Set(results.map(result =>
                result.kind === 'group'
                    ? `group:${result.group_id}`
                    : `direct:${result.conversation_id}`
            ));

            function addResult(key, result) {
                if (seen.has(key)) return;
                seen.add(key);
                results.push(result);
            }

            if (scope !== 'groups') {
                for (let start = 0; start < users.length; start += 6) {
                    if (requestId !== state.messageSearchRequestId ||
                        state.mode !== 'search') return;

                    await Promise.all(
                        users.slice(start, start + 6).map(async user => {
                            const matched = [
                                user.username,
                                user.email
                            ].some(value =>
                                String(value || '').toLowerCase().includes(keyword)
                            );

                            const data = await safeGet(
                                `/api/admin/users/${Number(user.id)}/conversations?q=${matched ? '' : q}&sort=newest&provider=all`,
                                '개인 대화 검색'
                            );

                            if (matched) {
                                results.push({
                                    kind: 'user',
                                    user_id: user.id,
                                    title: user.username,
                                    username: user.username,
                                    email: user.email,
                                    match_type: 'user',
                                    match_text: '사용자 이름 또는 이메일 일치',
                                    created_at: user.last_activity
                                });
                            }

                            (data.conversations || []).forEach(chat => {
                                addResult(`direct:${chat.id}`, {
                                    kind: 'direct',
                                    conversation_id: chat.id,
                                    title: chat.title,
                                    username: user.username,
                                    email: user.email,
                                    match_type: matched ? 'user_chat' : 'title',
                                    match_text: chat.preview || '',
                                    created_at: chat.updated_at
                                });
                            });
                        })
                    );
                }
            }

            (groupData.groups || []).forEach(group => {
                addResult(`group:${group.id}`, {
                    kind: 'group',
                    group_id: group.id,
                    title: group.name,
                    sender_name: (group.members || []).join(', '),
                    match_type: 'group_info',
                    match_text: group.preview || '',
                    created_at: group.updated_at
                });
            });

            if (requestId !== state.messageSearchRequestId ||
                state.mode !== 'search') return;

            const notices = [
                '사용자, 대화 제목, 그룹 정보 및 메시지를 함께 검색합니다.'
            ];

            if (messageData.notice) notices.push(messageData.notice);

            if (errors.length) {
                notices.push(
                    '일부 검색 실패: ' +
                    [...new Set(errors)].join(', ')
                );
            }

            renderMessageSearchResults({
                results,
                notice: notices.join(' ')
            });

        } catch (error) {
            if (requestId !== state.messageSearchRequestId ||
                state.mode !== 'search') return;

            el.conversationCount.textContent = '0';
            el.conversationsList.innerHTML =
                `<div class="empty-state error-text">${escapeHTML(error.message)}</div>`;
        } finally {
            if (requestId === state.messageSearchRequestId) {
                el.messageSearchButton.disabled = false;
            }
        }
    }
    async function openMessageSearchResult(index) {
        const result = state.messageSearchResults[index];
        if (!result) return;

        if (result.kind === 'user') {
            document.getElementById('usersMode')?.click();
            el.userSearch.value = result.email || result.username;
            await loadUsers({ preserveSelection: false });
            await selectUser(Number(result.user_id));
            return;
        }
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
                ? `/api/admin/groups/${Number(result.group_id)}${result.message_id ? "?focus_message_id=" + encodeURIComponent(result.message_id) : ""}`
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
                if (!['title', 'user_chat'].includes(result.match_type)) focusDirectSearchHit(result, data);
            }
            el.detailSubtitle.textContent += ' · 통합 검색 결과';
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
            const target = selected;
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

    const byId = id => document.getElementById(id);

    async function refreshDashboard() {
        try {
            const data = await apiGet('/api/admin/users?q=');
            const users = data.users || [];
            const set = (id, value) => {
                byId(id).textContent = value;
            };

            set('dashUsers', users.length);
            set('dashChats', users.reduce((n,u) => n + Number(u.conversation_count || 0), 0));
            set('dashMessages', users.reduce((n,u) => n + Number(u.message_count || 0), 0));

            const usage = {GPT:0, Claude:0, Gemini:0};

            users.forEach(u => {
                Object.entries(u.provider_usage || {}).forEach(([key,count]) => {
                    const name = providerNames[key.toLowerCase()];
                    if (name in usage) usage[name] += Number(count);
                });
            });

            Object.entries(usage).forEach(([name,count]) => {
                set('dash' + name, count);
            });

            byId('dashActivity').innerHTML = users.map(u => `
                <button type="button" class="dashboard-activity" data-uid="${Number(u.id)}">
                    <span class="activity-avatar">${escapeHTML((u.username || '?')[0])}</span>
                    <span class="activity-info">
                        <strong>${escapeHTML(u.username)}</strong>
                        <small>${escapeHTML(u.email)}</small>
                    </span>
                    <span>대화 ${Number(u.conversation_count || 0)}개</span>
                    <span>${escapeHTML(relativeTime(u.last_activity))}</span>
                </button>
            `).join('') || '사용자가 없습니다.';
        } catch (error) {
            byId('dashActivity').textContent = error.message;
        }
    }

    function openPage(page) {
        const home = page === 'dashboard';

        byId('adminDashboard').hidden = !home;
        byId('adminPageToolbar').hidden = home;
        el.workspace.hidden = home;

        document.querySelectorAll('.sidebar-link').forEach(button => {
            button.classList.toggle('active', button.id === page + 'Mode');
        });

        const tabs = document.querySelector('.admin-nav-mode');
        if (tabs) tabs.hidden = page !== 'chats';

        byId('searchTargetWrap').hidden = page !== 'searchPage';

        if (home) {
            void refreshDashboard();
            return;
        }

        byId('adminPageTitle').textContent = {
            users: '사용자 관리',
            chats: '대화 관리',
            searchPage: '통합 검색'
        }[page];

        el.userSearch.value = '';
        el.conversationSearch.value = '';

        if (page === 'searchPage') {
            byId('searchTarget').value = 'search';
            setMode('search');
        } else {
            setMode('direct');
        }
    }

    ['dashboard','users','chats','searchPage'].forEach(page => {
        byId(page + 'Mode').addEventListener('click', () => openPage(page));
    });

    byId('dashAllUsers').addEventListener('click', () => openPage('users'));

    byId('dashActivity').addEventListener('click', async event => {
        const button = event.target.closest('[data-uid]');
        if (!button) return;
        byId('usersMode').click();
    });

    byId('searchTarget').addEventListener('change', event => {
        el.conversationSearch.value = '';
        const mode = event.target.value;
        setMode(mode === 'users' ? 'direct' : mode);
        if (mode === 'users') el.userSearch.focus();
        else el.conversationSearch.focus();
    });

    const profile = document.querySelector('.admin-profile');

    document.addEventListener('click', event => {
        if (profile && !profile.contains(event.target)) {
            profile.open = false;
        }
    });

    openPage('dashboard');
})();


/* ISF_LAYOUT_START */
(() => {
    const sidebar = document.getElementById('dashboardMode')?.closest('aside');
    const workspace = document.querySelector('.admin-workspace');
    const dashboard = document.getElementById('adminDashboard') ||
        document.getElementById('dashboard');
    const toolbar = document.getElementById('adminPageToolbar') ||
        document.querySelector('.pagebar');
    const header = document.querySelector('.admin-topbar');

    if (!sidebar || !workspace || !dashboard || !toolbar || !header) {
        console.error('ISF layout elements not found');
        return;
    }

    const content = workspace.parentElement;
    const shell = sidebar.parentElement;

    sidebar.classList.add('isf-sidebar');
    content.classList.add('isf-content');
    shell.classList.add('isf-shell');
    header.classList.add('isf-header');
    toolbar.classList.add('isf-toolbar');
    dashboard.classList.add('isf-dashboard');

    let toggle = document.getElementById('sidebarToggle');

    if (!toggle) {
        toggle = document.createElement('button');
        toggle.id = 'sidebarToggle';
        toggle.type = 'button';
        sidebar.appendChild(toggle);
    }

    toggle.classList.add('isf-sidebar-toggle');

    toggle.innerHTML = `
        <svg width="21" height="21" viewBox="0 0 24 24"
             fill="none" stroke="currentColor" stroke-width="1.7">
            <rect x="3" y="4" width="18" height="16" rx="3"/>
            <path d="M9 4v16"/>
        </svg>
    `;

    function setCollapsed(collapsed) {
        shell.classList.toggle('isf-collapsed', collapsed);
        toggle.setAttribute('aria-expanded', String(!collapsed));
        toggle.title = collapsed ? '사이드바 펼치기' : '사이드바 접기';
        toggle.setAttribute('aria-label', toggle.title);
    }

    setCollapsed(false);

    toggle.addEventListener('click', () => {
        setCollapsed(!shell.classList.contains('isf-collapsed'));
    });

    sidebar.querySelectorAll('.sidebar-link').forEach(button => {
        button.title = button.textContent.trim();
    });
})();
/* ISF_LAYOUT_END */


/* ISF_DROPDOWN_START */
(() => {
    const select = document.getElementById('messageSearchScope');
    if (!select || select.dataset.customized) return;

    select.dataset.customized = 'true';

    const labels = {
        all: '전체',
        direct: '1:1',
        groups: '그룹 대화'
    };

    Array.from(select.options).forEach(option => {
        if (labels[option.value]) {
            option.textContent = labels[option.value];
        }
    });

    const wrapper = document.createElement('div');
    wrapper.className = 'isf-select';

    const trigger = document.createElement('button');
    trigger.type = 'button';
    trigger.className = 'isf-select-trigger';
    trigger.setAttribute('aria-haspopup', 'listbox');
    trigger.setAttribute('aria-expanded', 'false');

    const label = document.createElement('span');

    trigger.appendChild(label);
    trigger.insertAdjacentHTML('beforeend', `
        <svg width="16" height="16" viewBox="0 0 24 24"
             fill="none" stroke="currentColor" stroke-width="1.8">
            <path d="m6 9 6 6 6-6"/>
        </svg>
    `);

    const menu = document.createElement('div');
    menu.className = 'isf-select-menu';
    menu.setAttribute('role', 'listbox');
    menu.hidden = true;

    select.before(wrapper);
    wrapper.append(select, trigger, menu);
    select.hidden = true;

    function close() {
        menu.hidden = true;
        trigger.setAttribute('aria-expanded', 'false');
    }

    function sync() {
        label.textContent =
            select.selectedOptions[0]?.textContent || '전체';

        menu.querySelectorAll('button').forEach(button => {
            const active = button.dataset.value === select.value;
            button.classList.toggle('selected', active);
            button.setAttribute('aria-selected', String(active));
        });
    }

    Array.from(select.options).forEach(option => {
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'isf-select-option';
        button.dataset.value = option.value;
        button.setAttribute('role', 'option');

        const text = document.createElement('span');
        text.textContent = option.textContent;

        button.appendChild(text);
        button.insertAdjacentHTML('beforeend', `
            <svg width="16" height="16" viewBox="0 0 24 24"
                 fill="none" stroke="currentColor" stroke-width="2">
                <path d="m5 12 4 4L19 6"/>
            </svg>
        `);

        button.addEventListener('click', () => {
            select.value = option.value;
            select.dispatchEvent(new Event('change', {
                bubbles: true
            }));
            sync();
            close();
            trigger.focus();
        });

        menu.appendChild(button);
    });

    trigger.addEventListener('click', () => {
        sync();
        menu.hidden = !menu.hidden;
        trigger.setAttribute(
            'aria-expanded',
            String(!menu.hidden)
        );
    });

    select.addEventListener('change', sync);

    document.addEventListener('click', event => {
        if (!wrapper.contains(event.target)) close();
    });

    wrapper.addEventListener('keydown', event => {
        if (event.key === 'Escape') {
            close();
            trigger.focus();
        }
    });

    sync();
})();
/* ISF_DROPDOWN_END */


/* ISF_USERS_PAGE_START */
(() => {
    const workspace = document.querySelector('.admin-workspace');
    const usersMode = document.getElementById('usersMode');
    const chatsMode = document.getElementById('chatsMode');

    if (!workspace || !usersMode || !chatsMode) return;
    if (document.getElementById('isfUsersPage')) return;

    const page = document.createElement('section');
    page.id = 'isfUsersPage';
    page.hidden = true;

    page.innerHTML = `
        <div class="isf-user-stats">
            <article>
                <span>조회된 사용자</span>
                <strong id="upUsers">—</strong>
            </article>
            <article>
                <span>개인 대화</span>
                <strong id="upChats">—</strong>
            </article>
            <article>
                <span>개인 메시지</span>
                <strong id="upMessages">—</strong>
            </article>
        </div>

        <div class="isf-user-card">
            <div class="isf-user-card-header">
                <h2>사용자 목록</h2>
                <input id="upSearch" type="search"
                    placeholder="이름 또는 이메일 검색"
                    autocomplete="off">
            </div>

            <div class="isf-user-table-wrap">
                <table class="isf-user-table">
                    <thead>
                        <tr>
                            <th>사용자</th>
                            <th>가입일</th>
                            <th>개인 대화</th>
                            <th>메시지</th>
                            <th>최근 활동</th>
                            <th></th>
                        </tr>
                    </thead>
                    <tbody id="upList"></tbody>
                </table>
            </div>
        </div>

        <div id="upDetail" class="isf-user-card">
            <div class="isf-user-empty">
                사용자를 선택하면 상세 정보가 표시됩니다.
            </div>
        </div>
    `;

    workspace.before(page);

    const $ = id => document.getElementById(id);

    const esc = value => String(value ?? '').replace(
        /[&<>"']/g,
        c => ({
            '&':'&amp;',
            '<':'&lt;',
            '>':'&gt;',
            '"':'&quot;',
            "'":'&#39;'
        }[c])
    );

    const date = value => {
        if (!value) return '—';
        const d = new Date(value);
        return Number.isNaN(d.getTime())
            ? '—'
            : d.toLocaleDateString('ko-KR');
    };

    let users = [];
    let selected = null;
    let requestId = 0;

    function renderUsers() {
        const query = $('upSearch').value.trim().toLowerCase();

        const filtered = users.filter(user =>
            [user.username, user.email].some(value =>
                String(value || '').toLowerCase().includes(query)
            )
        );

        $('upList').innerHTML = filtered.map(user => `
            <tr data-uid="${Number(user.id)}"
                class="${selected === Number(user.id) ? 'selected' : ''}">
                <td>
                    <div class="isf-user-identity">
                        <span class="isf-user-avatar">
                            ${esc((user.username || '?')[0])}
                        </span>
                        <div>
                            <strong>${esc(user.username)}</strong>
                            <small>${esc(user.email)}</small>
                        </div>
                    </div>
                </td>
                <td>${date(user.created_at || user.joined_at)}</td>
                <td>${Number(user.conversation_count || 0)}개</td>
                <td>${Number(user.message_count || 0)}개</td>
                <td>${date(user.last_activity)}</td>
                <td>
                    <button type="button" class="isf-user-view"
                        data-view="${Number(user.id)}">
                        ${selected === Number(user.id) ? '접기' : '상세 보기'}
                    </button>
                </td>
            </tr>
        `).join('') || `
            <tr>
                <td colspan="6" class="isf-user-empty">
                    검색 결과가 없습니다.
                </td>
            </tr>
        `;
    }

    function showUser(id) {
        const user = users.find(u => Number(u.id) === id);
        if (!user) return;

        selected = id;
        renderUsers();

        const usage = {GPT:0, Claude:0, Gemini:0};

        const names = {
            gpt:'GPT', openai:'GPT',
            claude:'Claude', anthropic:'Claude',
            gemini:'Gemini', google:'Gemini'
        };

        Object.entries(user.provider_usage || {}).forEach(([key,n]) => {
            const name = names[key.toLowerCase()];
            if (name) usage[name] += Number(n || 0);
        });

        $('upDetail').innerHTML = `
            <div class="isf-user-card-header">
                <div class="isf-user-identity">
                    <span class="isf-user-avatar large">
                        ${esc((user.username || '?')[0])}
                    </span>
                    <div>
                        <h2>${esc(user.username)}</h2>
                        <small>${esc(user.email)}</small>
                    </div>
                </div>
                <button type="button" id="upOpenChat"
                    class="isf-user-primary">
                    대화 조회 →
                </button>
            </div>

            <div class="isf-user-detail-meta">
                <span>가입일 ${date(user.created_at || user.joined_at)}</span>
                <span>개인 대화 ${Number(user.conversation_count || 0)}개</span>
                <span>메시지 ${Number(user.message_count || 0)}개</span>
            </div>

            <h3>AI 모델 사용 현황</h3>

            <div class="isf-user-models">
                ${Object.entries(usage).map(([name,n]) => `
                    <div>
                        <span>${name}</span>
                        <strong>${n}</strong>
                    </div>
                `).join('')}
            </div>
        `;

        $('upOpenChat').addEventListener('click', () => {
            chatsMode.click();

            const input = $('userSearch');
            if (!input) return;

            input.value = user.email || user.username;
            input.dispatchEvent(new Event('input', {bubbles:true}));

            const list = $('usersList');
            if (!list) return;

            const select = () => {
                const button = list.querySelector(
                    '[data-user-id="' + id + '"]'
                );

                if (!button) return false;
                button.click();
                return true;
            };

            const observer = new MutationObserver(() => {
                if (select()) observer.disconnect();
            });

            observer.observe(list, {
                childList:true,
                subtree:true
            });

            setTimeout(() => observer.disconnect(), 5000);
        });
    }

    async function load() {
        const current = ++requestId;

        try {
            const response = await fetch('/api/admin/users?q=', {
                credentials:'same-origin'
            });

            if (response.status === 401) {
                location.href = '/login';
                return;
            }

            if (!response.ok) {
                throw new Error('사용자 정보를 불러오지 못했습니다.');
            }

            const data = await response.json();

            if (current !== requestId) return;

            users = data.users || [];

            $('upUsers').textContent = users.length;

            $('upChats').textContent = users.reduce(
                (n,u) => n + Number(u.conversation_count || 0), 0
            );

            $('upMessages').textContent = users.reduce(
                (n,u) => n + Number(u.message_count || 0), 0
            );

            renderUsers();

            if (selected !== null) showUser(selected);

        } catch (error) {
            $('upList').innerHTML = `
                <tr><td colspan="6" class="isf-user-empty">
                    ${esc(error.message)}
                </td></tr>
            `;
        }
    }

    $('upSearch').addEventListener('input', renderUsers);

        $('upDetail').hidden = true;

    $('upList').addEventListener('click', event => {
        const button = event.target.closest('[data-view]');
        if (!button) return;

        const id = Number(button.dataset.view);

        if (selected === id && !$('upDetail').hidden) {
            selected = null;
            $('upDetail').hidden = true;
            renderUsers();
            return;
        }

        $('upDetail').hidden = false;
        showUser(id);
    });

    async function openUsersPage(userId = null) {
        workspace.hidden = true;
        page.hidden = false;
        $('upSearch').value = '';
        selected = userId;
        $('upDetail').hidden = true;

        await load();

        if (userId !== null && users.some(u => Number(u.id) === userId)) {
            $('upDetail').hidden = false;
            showUser(userId);
        }
    }

    usersMode.addEventListener('click', () => {
        void openUsersPage();
    });

    $('dashActivity').addEventListener('click', event => {
        const button = event.target.closest('[data-uid]');
        if (!button) return;

        event.stopImmediatePropagation();
        usersMode.click();
        void openUsersPage(Number(button.dataset.uid));
    }, true);

    ['dashboardMode','chatsMode','searchPageMode'].forEach(id => {
        $(id)?.addEventListener('click', () => {
            page.hidden = true;
        });
    });
})();
/* ISF_USERS_PAGE_END */





/* ISF_UNIFIED_CHAT_START */
(() => {
    function init() {
        const chat = document.getElementById('chatsMode');
        const search = document.getElementById('searchPageMode');
        const direct = document.getElementById('adminDirectMode');
        const group = document.getElementById('adminGroupMode');
        const mode = document.getElementById('adminSearchMode');
        const toolbar = document.getElementById('adminPageToolbar');
        const title = document.getElementById('adminPageTitle');

        if (![chat, search, direct, group, mode, toolbar, title].every(Boolean)) {
            console.error('ISF: Missing navigation elements');
            return;
        }

        const tabs = direct.parentElement;

        const tab = document.createElement('button');
        tab.type = 'button';
        tab.id = 'isfUnifiedChatTab';
        tab.textContent = '통합 검색';
        tabs.appendChild(tab);

        const form = document.createElement('form');
        form.id = 'isfUnifiedChatBar';
        form.hidden = true;
        form.innerHTML = `
            <input type="search"
                placeholder="사용자, 대화 제목, 메시지 검색"
                aria-label="통합 검색">
            <button type="submit">검색</button>
        `;

        toolbar.after(form);

        const active = el =>
            el.classList.contains('active') ||
            el.classList.contains('is-active') ||
            el.getAttribute('aria-selected') === 'true';

        function sync() {
            const searching = active(search) ||
                (!toolbar.hidden && active(mode));

            const visible = !toolbar.hidden &&
                (active(chat) || searching);

            form.hidden = !visible;

            chat.classList.toggle(
                'isf-chat-selected', searching && visible
            );

            tab.classList.toggle('active', searching);
            tabs.classList.toggle('isf-search-active', searching && visible);

            if (searching && visible) {
                title.textContent = '대화 관리';
            }
        }

        tab.addEventListener('click', () => {
            search.click();
            requestAnimationFrame(sync);
        });

        [direct, group].forEach(button => {
            button.addEventListener('click', event => {
                if (!active(search)) return;

                event.stopImmediatePropagation();
                chat.click();
                button.click();
                requestAnimationFrame(sync);
            }, true);
        });

        form.addEventListener('submit', event => {
            event.preventDefault();

            const query = form.querySelector('input').value.trim();
            if (!query) return;

            search.click();

            requestAnimationFrame(() => {
                const input = document.getElementById('conversationSearch');
                const button = document.getElementById('messageSearchButton');

                if (input && button) {
                    input.value = query;
                    input.dispatchEvent(
                        new Event('input', { bubbles: true })
                    );
                    button.click();
                }

                sync();
            });
        });

        document.addEventListener('click', () => {
            requestAnimationFrame(sync);
        });

        sync();
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
/* ISF_UNIFIED_CHAT_END */


/* ISF_FILTER_UI_START */
(() => {
    function initFilters() {
        const filters = [
            'sortSelect',
            'modelFilter',
            'messageSearchScope'
        ];

        function closeAll() {
            document.querySelectorAll('.isf-filter-menu')
                .forEach(menu => menu.hidden = true);

            document.querySelectorAll('.isf-filter-button')
                .forEach(button =>
                    button.setAttribute('aria-expanded', 'false')
                );
        }

        filters.forEach(id => {
            const select = document.getElementById(id);

            if (!select || select.dataset.isfFilter) return;

            select.dataset.isfFilter = 'true';

            const wrap = document.createElement('div');
            wrap.className = 'isf-filter';

            select.before(wrap);
            wrap.appendChild(select);

            const button = document.createElement('button');
            button.type = 'button';
            button.className = 'isf-filter-button';
            button.setAttribute('aria-expanded', 'false');

            const label = document.createElement('span');

            button.appendChild(label);
            wrap.appendChild(button);

            const menu = document.createElement('div');
            menu.className = 'isf-filter-menu';
            menu.hidden = true;

            wrap.appendChild(menu);

            function render() {
                label.textContent =
                    select.selectedOptions[0]?.textContent || '';

                button.disabled = select.disabled;
                menu.replaceChildren();

                [...select.options].forEach(option => {
                    const item = document.createElement('button');

                    item.type = 'button';
                    item.className = 'isf-filter-option';
                    item.textContent = option.textContent;
                    item.disabled = option.disabled;

                    item.classList.toggle(
                        'selected',
                        option.selected
                    );

                    item.addEventListener('click', () => {
                        select.value = option.value;

                        select.dispatchEvent(
                            new Event('change', {
                                bubbles: true
                            })
                        );

                        render();
                        closeAll();
                        button.focus();
                    });

                    menu.appendChild(item);
                });
            }

            button.addEventListener('click', event => {
                event.stopPropagation();

                const opening = menu.hidden;

                closeAll();
                render();

                menu.hidden = !opening;

                button.setAttribute(
                    'aria-expanded',
                    String(opening)
                );
            });

            select.addEventListener('change', render);

            new MutationObserver(render).observe(select, {
                attributes: true,
                childList: true,
                subtree: true
            });

            render();
        });

        document.addEventListener('click', event => {
            if (!event.target.closest('.isf-filter')) {
                closeAll();
            }
        });

        document.addEventListener('keydown', event => {
            if (event.key === 'Escape') closeAll();
        });
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initFilters);
    } else {
        initFilters();
    }
})();
/* ISF_FILTER_UI_END */

/* ISF_READABILITY_START */
(() => {
    function init() {
        const get = id => document.getElementById(id);
        const workspace = document.querySelector('.admin-workspace');
        const bar = get('isfUnifiedChatBar');
        const search = get('conversationSearch');
        const searchButton = get('messageSearchButton');
        const searchOptions = get('messageSearchOptions');
        const searchTab = get('isfUnifiedChatTab');
        const searchPage = get('searchPageMode');

        if (!workspace || !bar || !search) return;

        const userPanel = get('usersList')?.closest('.admin-panel') ||
            [...workspace.children].find(el => el.contains(get('usersList')));

        const listPanel = [...workspace.children].find(
            el => el.contains(get('conversationsList'))
        );

        const detailPanel = [...workspace.children].find(
            el => el.contains(get('messagesArea'))
        );

        userPanel?.classList.add('isf-user-column');
        listPanel?.classList.add('isf-list-column');
        detailPanel?.classList.add('isf-detail-column');

        const filters = document.createElement('div');
        filters.className = 'isf-top-search-filters';
        filters.hidden = true;
        bar.after(filters);

        const controls = ['searchTargetWrap', 'messageSearchScope']
            .map(get)
            .filter(Boolean)
            .map(el => el.closest('.isf-filter') || el);

        const positions = controls.map(el => {
            const marker = document.createComment('filter-position');
            el.before(marker);
            return { el, marker };
        });

        const isActive = el => el && (
            el.classList.contains('active') ||
            el.classList.contains('is-active') ||
            el.getAttribute('aria-selected') === 'true'
        );

        function sync() {
            const searching = Boolean(
                isActive(searchTab) || isActive(searchPage)
            );

            workspace.classList.toggle('isf-wide-search', searching);
            workspace.classList.toggle(
                'isf-wide-direct',
                !searching && isActive(get('adminDirectMode'))
            );

            filters.hidden = !searching || bar.hidden;

            search.classList.toggle('isf-duplicate-search', searching);
            searchButton?.classList.toggle('isf-duplicate-search', searching);

            const hint = get('messageSearchHint');
            hint?.classList.toggle('isf-duplicate-search', searching);

            positions.forEach(({el, marker}) => {
                if (searching) {
                    if (el.parentElement !== filters) filters.append(el);
                } else if (el.previousSibling !== marker) {
                    marker.after(el);
                }
            });

            if (searchOptions) {
                searchOptions.classList.toggle(
                    'isf-empty-search-options', searching
                );
            }
        }

        const labels = [
            'ACCOUNTS', 'CONVERSATIONS',
            'CHAT DETAIL', 'UNIFIED SEARCH'
        ];

        function cleanLabels() {
            workspace.querySelectorAll('span, p, div, small').forEach(el => {
                if (!el.children.length &&
                    labels.includes(el.textContent.trim())) {
                    el.classList.add('isf-hidden-label');
                }
            });
        }

        document.addEventListener('click', () => {
            requestAnimationFrame(() => {
                sync();
                cleanLabels();
            });
        });

        const observer = new MutationObserver(cleanLabels);
        observer.observe(workspace, {
            childList: true,
            subtree: true
        });

        sync();
        cleanLabels();
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
/* ISF_READABILITY_END */



/* ISF_PAGE_RESTORE_START */
document.addEventListener('DOMContentLoaded', () => {
    const ids = [
        'dashboardMode',
        'usersMode',
        'chatsMode',
        'adminDirectMode',
        'adminGroupMode',
        'isfUnifiedChatTab'
    ];

    const key = 'isf-admin-current-page';
    const saved = sessionStorage.getItem(key);

    if (ids.includes(saved)) {
        if (['adminDirectMode', 'adminGroupMode',
             'isfUnifiedChatTab'].includes(saved)) {
            document.getElementById('chatsMode')?.click();
        }

        document.getElementById(saved)?.click();
    }

    document.addEventListener('click', event => {
        const button = event.target.closest('button');
        if (!button) return;

        if (ids.includes(button.id)) {
            sessionStorage.setItem(key, button.id);
        }

        if (button.id === 'searchPageMode') {
            sessionStorage.setItem(key, 'isfUnifiedChatTab');
        }
    });
});
/* ISF_PAGE_RESTORE_END */

/* ISF_DRILLDOWN_UI_START */
(() => {
    function init() {
        const workspace = document.querySelector('.admin-workspace');
        const usersList = document.getElementById('usersList');
        const conversationsList = document.getElementById('conversationsList');
        const messagesArea = document.getElementById('messagesArea');
        const directMode = document.getElementById('adminDirectMode');
        const chatsMode = document.getElementById('chatsMode');
        const userSearch = document.getElementById('userSearch');

        if (!workspace || !usersList || !conversationsList ||
            !messagesArea || !directMode || !chatsMode || !userSearch) return;

        const panels = [...workspace.children];
        const usersPanel = panels.find(p => p.contains(usersList));
        const listPanel = panels.find(p => p.contains(conversationsList));
        const detailPanel = panels.find(p => p.contains(messagesArea));

        if (!usersPanel || !listPanel || !detailPanel) return;

        usersPanel.classList.add('isf-user-column');
        listPanel.classList.add('isf-list-column');
        detailPanel.classList.add('isf-detail-column');

        const back = document.createElement('button');
        back.type = 'button';
        back.className = 'isf-back-users';
        back.textContent = '\u2190 \uc0ac\uc6a9\uc790 \ubaa9\ub85d';
        back.hidden = true;
        listPanel.prepend(back);

        let selected = false;

        function sync() {
            const enabled =
                chatsMode.classList.contains('active') &&
                directMode.getAttribute('aria-selected') === 'true' &&
                !workspace.classList.contains('group-mode');

            workspace.classList.toggle('isf-drilldown', enabled);
            workspace.classList.toggle('isf-show-users', enabled && !selected);

            back.hidden = !enabled || !selected;

            if (enabled) {
                workspace.style.setProperty(
                    'grid-template-columns',
                    'minmax(0, 25fr) minmax(0, 75fr)',
                    'important'
                );

                workspace.style.setProperty(
                    'grid-template-areas', 'none', 'important'
                );

                workspace.style.setProperty(
                    'width', '100%', 'important'
                );
            } else {
                workspace.style.removeProperty('grid-template-columns');
                workspace.style.removeProperty('grid-template-areas');
                workspace.style.removeProperty('width');
            }
        }

        usersList.addEventListener('click', event => {
            if (!event.target.closest('[data-user-id]')) return;

            selected = true;
            sync();
        });

        back.addEventListener('click', () => {
            selected = false;
            userSearch.value = '';

            userSearch.dispatchEvent(new KeyboardEvent('keydown', {
                key: 'Escape',
                bubbles: true
            }));

            sync();
        });

        document.addEventListener('click', event => {
            const button = event.target.closest('button');
            if (!button) return;

            if (button.id === 'chatsMode' ||
                button.id === 'adminDirectMode') {
                selected = false;
            }

            requestAnimationFrame(sync);
        });

        const observer = new MutationObserver(sync);

        [chatsMode, directMode].forEach(element => {
            observer.observe(element, {
                attributes: true,
                attributeFilter: ['class', 'aria-selected']
            });
        });

        sync();
    }

    if (document.readyState === 'complete') {
        init();
    } else {
        window.addEventListener('load', init, { once: true });
    }
})();
/* ISF_DRILLDOWN_UI_END */

/* ISF_SEARCH_TABS_START */
(() => {
    function init() {
        const workspace = document.querySelector('.admin-workspace');
        const list = document.getElementById('conversationsList');
        const scope = document.getElementById('messageSearchScope');
        const searchBar = document.getElementById('isfUnifiedChatBar');
        const searchButton = document.getElementById('messageSearchButton');
        const searchInput = document.getElementById('conversationSearch');

        if (!workspace || !list || !scope ||
            !searchBar || !searchButton || !searchInput) return;

        const tabs = document.createElement('div');
        tabs.className = 'isf-result-tabs';

        const options = [
            ['all', '\uc804\uccb4'],
            ['direct', '1:1'],
            ['groups', '\uadf8\ub8f9']
        ];

        options.forEach(([value, label]) => {
            const button = document.createElement('button');

            button.type = 'button';
            button.textContent = label;
            button.dataset.scope = value;

            button.addEventListener('click', () => {
                scope.value = value;

                scope.dispatchEvent(new Event('change', {
                    bubbles: true
                }));

                update();

                if (searchInput.value.trim().length >= 2) {
                    searchButton.click();
                }
            });

            tabs.appendChild(button);
        });

        list.before(tabs);

        function update() {
            const searching =
                workspace.classList.contains('isf-wide-search') ||
                workspace.classList.contains('search-mode');

            tabs.hidden = !searching;

            tabs.querySelectorAll('button').forEach(button => {
                const active = button.dataset.scope === scope.value;
                button.classList.toggle('active', active);
                button.setAttribute('aria-pressed', String(active));
            });
        }

        scope.addEventListener('change', update);

        new MutationObserver(update).observe(workspace, {
            attributes: true,
            attributeFilter: ['class']
        });

        update();
    }

    if (document.readyState === 'complete') {
        init();
    } else {
        window.addEventListener('load', init, { once: true });
    }
})();
/* ISF_SEARCH_TABS_END */

/* ISF_HIGHLIGHT_START */
(() => {
    function init() {
        const bar = document.getElementById('isfUnifiedChatBar');
        const messages = document.getElementById('messagesArea');
        const results = document.getElementById('conversationsList');

        if (!bar || !messages || !results) return;

        const input = bar.querySelector('input');
        if (!input) return;

        let pending = false;

        function update() {
            pending = false;
            observer.disconnect();

            try {
                [messages, results].forEach(root => {
                    root.querySelectorAll('mark.isf-keyword').forEach(mark => {
                        const parent = mark.parentNode;
                        mark.replaceWith(document.createTextNode(mark.textContent));
                        parent.normalize();
                    });
                });

                const mode = document.getElementById('adminSearchMode');
                const tab = document.getElementById('isfUnifiedChatTab');
                const searching = [mode, tab].some(el => el && (
                    el.classList.contains('active') ||
                    el.getAttribute('aria-selected') === 'true'
                ));

                const query = input.value.trim();
                if (!searching || !query) return;

                const pattern = new RegExp(
                    query.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'),
                    'gi'
                );

                const targets = [
                    ...messages.querySelectorAll('.message-bubble'),
                    ...results.querySelectorAll(
                        '.search-result-card .conversation-preview, ' +
                        '.search-result-card .conversation-card-title'
                    )
                ];

                targets.forEach(target => {
                    const walker = document.createTreeWalker(
                        target, NodeFilter.SHOW_TEXT
                    );

                    const nodes = [];
                    while (walker.nextNode()) {
                        nodes.push(walker.currentNode);
                    }

                    nodes.forEach(node => {
                        const value = node.nodeValue;
                        pattern.lastIndex = 0;

                        if (!pattern.test(value)) return;

                        pattern.lastIndex = 0;
                        const fragment = document.createDocumentFragment();
                        let offset = 0;

                        for (const match of value.matchAll(pattern)) {
                            fragment.append(
                                value.slice(offset, match.index)
                            );

                            const mark = document.createElement('mark');
                            mark.className = 'isf-keyword';
                            mark.textContent = match[0];
                            fragment.append(mark);

                            offset = match.index + match[0].length;
                        }

                        fragment.append(value.slice(offset));
                        node.replaceWith(fragment);
                    });
                });
            } finally {
                observer.observe(messages, {
                    childList: true,
                    subtree: true
                });

                observer.observe(results, {
                    childList: true,
                    subtree: true
                });
            }
        }

        function schedule() {
            if (pending) return;
            pending = true;
            requestAnimationFrame(update);
        }

        const observer = new MutationObserver(schedule);

        input.addEventListener('input', schedule);
        bar.addEventListener('submit', schedule);
        document.addEventListener('click', schedule);

        schedule();
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
/* ISF_HIGHLIGHT_END */



/* ISF_HIGHLIGHT_SCROLL_START */
(() => {
    function init() {
        const area = document.getElementById('messagesArea');
        const exportBtn = document.getElementById('exportButton');
        const bar = document.getElementById('isfUnifiedChatBar');
        const input = bar?.querySelector('input');

        if (!area || !exportBtn || !input) return;

        const nav = document.createElement('div');
        nav.className = 'isf-find-nav';
        nav.hidden = true;

        nav.innerHTML = `
            <span class="isf-find-word"></span>
            <span class="isf-find-count">0 / 0</span>
            <button type="button" aria-label="Previous" title="Previous">
                <svg viewBox="0 0 24 24"><path d="m6 15 6-6 6 6"/></svg>
            </button>
            <button type="button" aria-label="Next" title="Next">
                <svg viewBox="0 0 24 24"><path d="m6 9 6 6 6-6"/></svg>
            </button>
        `;

        const actions = document.createElement('div');

actions.style.cssText = `
    display: flex;
    align-items: center;
    justify-content: flex-end;
    gap: 8px;
    margin-left: auto;
    flex-shrink: 0;
`;

exportBtn.before(actions);
actions.append(nav, exportBtn);

nav.style.marginRight = '0';

        const word = nav.querySelector('.isf-find-word');
        const count = nav.querySelector('.isf-find-count');
        const buttons = nav.querySelectorAll('button');

        let marks = [];
        let index = 0;
        let signature = '';
        let timer;

        function show(scroll = true) {
            marks.forEach((mark, i) => {
                mark.classList.toggle('isf-current-match', i === index);
            });

            count.textContent = `${index + 1} / ${marks.length}`;

            if (!scroll || !marks[index]) return;

            const target = marks[index];
            const top =
                target.getBoundingClientRect().top -
                area.getBoundingClientRect().top +
                area.scrollTop -
                area.clientHeight / 2 +
                target.offsetHeight / 2;

            area.scrollTo({
                top: Math.max(0, top),
                behavior: 'instant'
            });
        }

        function refresh() {
            const query = input.value.trim();
            marks = [...area.querySelectorAll('mark.isf-keyword')];

            nav.hidden = !query || !marks.length;

            if (nav.hidden) {
                signature = '';
                index = 0;
                return;
            }

            word.textContent = query;

            nav.style.height =
                `${exportBtn.getBoundingClientRect().height}px`;

            nav.style.borderRadius =
                getComputedStyle(exportBtn).borderRadius;

            const nextSignature = JSON.stringify([
                query,
                area.textContent,
                marks.length
            ]);

            const changed = nextSignature !== signature;
            signature = nextSignature;

            if (changed) {
                const hit = area.querySelector(
                    '.search-hit-highlight mark.isf-keyword'
                );

                index = Math.max(0, marks.indexOf(hit));
            }

            index = Math.min(index, marks.length - 1);
            show(changed);
        }

        function move(step) {
            if (!marks.length) return;
            index = (index + step + marks.length) % marks.length;
            show();
        }

        buttons[0].addEventListener('click', () => move(-1));
        buttons[1].addEventListener('click', () => move(1));

        function schedule() {
            clearTimeout(timer);
            timer = setTimeout(refresh, 180);
        }

        new MutationObserver(schedule).observe(area, {
            childList: true,
            subtree: true
        });

        input.addEventListener('input', schedule);
        schedule();
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
/* ISF_HIGHLIGHT_SCROLL_END */
