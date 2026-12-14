(() => {
    const app = document.querySelector('.app');
    const roomList = document.getElementById('groupRoomList');
    const createButton = document.getElementById('groupCreateButton');
    const joinToggle = document.getElementById('groupJoinToggle');
    const joinForm = document.getElementById('groupJoinForm');
    const joinInput = document.getElementById('groupJoinInput');
    const inviteCard = document.getElementById('groupInviteCard');
    const inviteUrl = document.getElementById('groupInviteUrl');
    const inviteCountdown = document.getElementById('groupInviteCountdown');
    const inviteCopy = document.getElementById('groupInviteCopy');
    const actionStatus = document.getElementById('groupActionStatus');
    const groupView = document.getElementById('groupChatView');
    const groupTitle = document.getElementById('groupChatTitle');
    const groupSubtitle = document.getElementById('groupChatSubtitle');
    const groupMessages = document.getElementById('groupChatMessages');
    const groupStatus = document.getElementById('groupChatStatus');
    const groupClose = document.getElementById('groupChatClose');
    const inviteAgain = document.getElementById('groupInviteAgain');
    const normalMessages = document.getElementById('messages');
    const normalComposer = document.querySelector('.composer-section');
    const sharedInput = document.getElementById('messageInput');
    const syncStatus = document.getElementById('syncStatus');
    const modelSelect = document.getElementById('modelSelect');
    const defaultPlaceholder = sharedInput?.placeholder || '무엇이든 물어보세요';
    const defaultSyncText = syncStatus?.textContent || '';
    const groupSyncText = '그룹 메시지는 서버에 바로 저장됩니다. AI를 부르려면 @AI로 시작하세요.';

    
    const personalPanel = document.querySelector('.sidebar-personal-panel');
    const groupPanel = document.querySelector('.group-sidebar-section');
    const modeButton = document.getElementById('sidebarModeButton');
    const modeLabel = document.getElementById('sidebarModeLabel');
    let groupSidebarMode = false;

    
    function setSidebarMode(enabled) {
        groupSidebarMode = enabled;
        sessionStorage.setItem(
            'isf_sidebar_mode',
            enabled ? 'group' : 'personal'
        );

        app.classList.toggle('group-sidebar-mode', enabled);
        groupPanel.hidden = !enabled;
        const newChat = document.getElementById('newChatButton');
        const label = newChat?.querySelector('span:last-child');
        if (label) {
            label.textContent = enabled
                ? '\uC0C8 \uADF8\uB8F9'
                : '\uC0C8 \uB300\uD654';
            newChat.title = label.textContent;
        }


        modeLabel.textContent = enabled
            ? '\uAC1C\uC778 AI \uB300\uD654'
            : '\uADF8\uB8F9 \uB300\uD654';
        modeButton.title = modeLabel.textContent;
        modeButton.setAttribute('aria-pressed', String(enabled));
    }

    let activeGroup = null;
    
    let pollTimer = null;
    let countdownTimer = null;
    let lastMessageId = 0;
    let pollInFlight = false;
    const seenMessageIds = new Set();

    document.addEventListener('DOMContentLoaded', () => {
        
        const savedSidebarMode = sessionStorage.getItem('isf_sidebar_mode');

        setSidebarMode(savedSidebarMode === 'group');



        
        document.getElementById('newChatButton')
            ?.addEventListener('click', (event) => {
                if (!groupSidebarMode) return;
                event.preventDefault();
                event.stopImmediatePropagation();
                createButton?.click();
            }, true);

modeButton?.addEventListener('click', () => {
            if (groupSidebarMode) {
                closeGroupChat();
            } else {
                setSidebarMode(true);
                if (app.classList.contains('sidebar-collapsed')) {
                    document.getElementById('sidebarToggleButton')?.click();
                }
            }
        });

        createButton?.addEventListener('click', createGroup);
    
        joinToggle?.addEventListener('click', () => {
            joinForm.hidden = !joinForm.hidden;
            if (!joinForm.hidden) joinInput?.focus();
        });
        joinForm?.addEventListener('submit', joinGroup);
        inviteCopy?.addEventListener('click', copyInvite);
        inviteAgain?.addEventListener('click', createAnotherInvite);
        groupClose?.addEventListener('click', closeGroupChat);
        void loadGroups();

        const inviteFromUrl = new URLSearchParams(window.location.search).get('group_invite');
        if (inviteFromUrl && joinInput) {
            setSidebarMode(true);
            joinInput.value = window.location.href;
            joinForm.hidden = false;
            setActionStatus('초대 링크를 확인한 뒤 참여 버튼을 눌러 주세요.');
        }
    });

    function setActionStatus(message) {
        if (actionStatus) actionStatus.textContent = message || '';
    }

    function setGroupStatus(message) {
        if (groupStatus) groupStatus.textContent = message || '';
        else if (syncStatus) syncStatus.textContent = message || (activeGroup ? groupSyncText : defaultSyncText);
    }

    async function apiFetch(url, options = {}) {
        const response = await fetch(url, {
            credentials: 'same-origin',
            ...options,
            headers: {
                ...(options.body ? { 'Content-Type': 'application/json' } : {}),
                ...(options.headers || {}),
            },
        });
        const result = await response.json().catch(() => ({}));
        if (!response.ok) {
            throw new Error(result.message || '요청을 처리하지 못했습니다.');
        }
        return result;
    }

    async function loadGroups() {
        if (!roomList) return;
        try {
            const result = await apiFetch('/api/groups');
            const groups = result.groups || [];
            renderGroups(groups);

            const savedId = sessionStorage.getItem('isf_active_group_id');

            if (groupSidebarMode && !activeGroup && savedId) {
                const savedGroup = groups.find(
                    group => String(group.id) === savedId
                );
                if (savedGroup) await openGroup(savedGroup);
            }
        } catch (error) {
            setActionStatus(error.message);
        }
    }

    function renderGroups(groups) {
        roomList.replaceChildren();
        if (!groups.length) {
            const empty = document.createElement('p');
            empty.className = 'empty-message';
            empty.textContent = '참여 중인 그룹 대화가 없습니다.';
            roomList.append(empty);
            return;
        }
        const orderedGroups = [
            ...groups.filter(group => group.is_pinned),
            ...groups.filter(group => !group.is_pinned),
        ];
        orderedGroups.forEach((group) => {
            const item = document.createElement('div');
            item.className = 'group-room-item';
            item.dataset.roomId = group.id;

            const button = document.createElement('button');
            button.type = 'button';
            button.className = 'group-room-button';
            button.dataset.roomId = group.id;
            button.classList.toggle('active', activeGroup?.id === group.id);
            button.setAttribute('aria-current', String(activeGroup?.id === group.id));
            const icon = document.createElement('span');
            icon.className = 'group-room-icon';
            icon.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75"/></svg>';
            const name = document.createElement('span');
            name.className = 'group-room-name';
            name.textContent = group.name;
            button.title = group.name;
            button.append(icon, name);
            if (group.is_pinned) {
                const pinned = document.createElement('span');
                pinned.className = 'group-room-pin-indicator';
                pinned.textContent = '★';
                pinned.setAttribute('aria-label', '고정됨');
                button.append(pinned);
            }
            button.addEventListener('click', () => openGroup(group));

            const menu = document.createElement('button');
            menu.type = 'button';
            menu.className = 'history-delete-btn group-room-menu-button';
            menu.textContent = '⋯';
            menu.title = '그룹 대화 관리';
            menu.setAttribute('aria-label', `${group.name} 관리`);
            menu.addEventListener('click', (event) => {
                event.stopPropagation();
                showGroupMenu(menu, group);
            });

            item.append(button, menu);
            roomList.append(item);
        });
    }

    function showGroupMenu(button, group) {
        const actions = [{
            label: group.is_pinned ? '고정 해제' : '고정',
            action: () => setGroupPinned(group, !group.is_pinned),
        }];
        if (group.is_owner) {
            actions.push({
                label: '이름 변경',
                action: () => renameGroup(group),
            });
            actions.push({
                label: '전체 그룹 삭제',
                danger: true,
                action: () => deleteGroup(group),
            });
        } else {
            actions.push({
                label: '그룹 대화 나가기',
                danger: true,
                action: () => leaveGroup(group),
            });
        }
        if (typeof window.openActionMenu === 'function') {
            window.openActionMenu(button, actions);
        }
    }

    async function setGroupPinned(group, pinned) {
        try {
            await apiFetch(`/api/groups/${group.id}/pin`, {
                method: 'PATCH',
                body: JSON.stringify({ pinned }),
            });
            await loadGroups();
            setActionStatus(pinned ? '그룹 대화를 고정했습니다.' : '그룹 고정을 해제했습니다.');
        } catch (error) {
            setActionStatus(error.message);
        }
    }

    async function renameGroup(group) {
        const name = window.prompt(
            '새 그룹 이름을 입력하세요. 변경된 이름은 모든 참여자에게 표시됩니다.',
            group.name
        );
        if (name === null || !name.trim()) return;
        try {
            const result = await apiFetch(`/api/groups/${group.id}`, {
                method: 'PATCH',
                body: JSON.stringify({ name: name.trim() }),
            });
            if (activeGroup?.id === group.id) {
                activeGroup = result.group;
                groupTitle.textContent = result.group.name;
            }
            await loadGroups();
            setActionStatus('그룹 이름을 모든 참여자에게 변경했습니다.');
        } catch (error) {
            setActionStatus(error.message);
        }
    }

    async function deleteGroup(group) {
        const confirmed = window.confirm(
            `'${group.name}' 그룹을 전체 삭제할까요? 참여자, 대화 기록, 첨부파일이 모두 삭제됩니다.`
        );
        if (!confirmed) return;
        try {
            await apiFetch(`/api/groups/${group.id}`, { method: 'DELETE' });
            if (activeGroup?.id === group.id) closeGroupChat();
            await loadGroups();
            setActionStatus('그룹 대화와 참여자 기록을 삭제했습니다.');
        } catch (error) {
            setActionStatus(error.message);
        }
    }

    async function leaveGroup(group) {
        const confirmed = window.confirm(
            `'${group.name}' 그룹에서 나갈까요? 내 참여만 해제되고 다른 참여자의 대화 기록은 유지됩니다.`
        );
        if (!confirmed) return;
        try {
            await apiFetch(`/api/groups/${group.id}/membership`, { method: 'DELETE' });
            if (activeGroup?.id === group.id) closeGroupChat();
            await loadGroups();
            setActionStatus('그룹 대화에서 나왔습니다.');
        } catch (error) {
            setActionStatus(error.message);
        }
    }

    async function createGroup() {
        createButton.disabled = true;
        setActionStatus('그룹 대화를 만들고 있습니다.');
        try {
            const result = await apiFetch('/api/groups', {
                method: 'POST',
                body: JSON.stringify({}),
            });
            inviteUrl.value = result.invite_url;
            inviteCard.hidden = false;
            showInviteCountdown(result.expires_at);
            setActionStatus('초대 링크가 준비됐습니다. 복사해 참여자에게 공유하세요.');
            await loadGroups();
            await openGroup(result.group);
        } catch (error) {
            setActionStatus(error.message);
        } finally {
            createButton.disabled = false;
        }
    }

    async function joinGroup(event) {
        event.preventDefault();
        const invite = joinInput.value.trim();
        if (!invite) {
            setActionStatus('초대 링크를 입력해 주세요.');
            return;
        }
        const submit = joinForm.querySelector('button[type="submit"]');
        submit.disabled = true;
        setActionStatus('초대 링크를 확인하고 있습니다.');
        try {
            const result = await apiFetch('/api/groups/join', {
                method: 'POST',
                body: JSON.stringify({ invite }),
            });
            joinInput.value = '';
            joinForm.hidden = true;
            if (new URLSearchParams(window.location.search).has('group_invite')) {
                window.history.replaceState({}, '', window.location.pathname);
            }
            setActionStatus('그룹 대화에 참여했습니다.');
            await loadGroups();
            await openGroup(result.group);
        } catch (error) {
            setActionStatus(error.message);
        } finally {
            submit.disabled = false;
        }
    }

    function showInviteCountdown(expiresAt) {
        clearInterval(countdownTimer);
        const expiry = Date.parse(expiresAt);
        const render = () => {
            const seconds = Math.max(0, Math.ceil((expiry - Date.now()) / 1000));
            inviteCountdown.textContent = seconds
                ? `남은 시간 ${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`
                : '초대 링크가 만료됐습니다.';
            if (!seconds) clearInterval(countdownTimer);
        };
        render();
        countdownTimer = setInterval(render, 1000);
    }

    async function copyInvite() {
        if (!inviteUrl.value) return;
        try {
            await navigator.clipboard.writeText(inviteUrl.value);
            setActionStatus('초대 링크를 복사했습니다.');
        } catch (_error) {
            inviteUrl.focus();
            inviteUrl.select();
            document.execCommand('copy');
            setActionStatus('초대 링크를 선택했습니다. Ctrl+C로 복사하세요.');
        }
    }

    async function createAnotherInvite() {
        if (!activeGroup) return;
        inviteAgain.disabled = true;
        setActionStatus('새 초대 링크를 만들고 있습니다.');
        try {
            const result = await apiFetch(`/api/groups/${activeGroup.id}/invites`, {
                method: 'POST',
                body: JSON.stringify({}),
            });
            inviteUrl.value = result.invite_url;
            inviteCard.hidden = false;
            showInviteCountdown(result.expires_at);
            setActionStatus('새 초대 링크가 준비됐습니다.');
        } catch (error) {
            setActionStatus(error.message);
        } finally {
            inviteAgain.disabled = false;
        }
    }

    async function openGroup(group) {
        setSidebarMode(true);
        activeGroup = group;
        sessionStorage.setItem('isf_active_group_id', String(group.id));
        clearInterval(pollTimer);
        seenMessageIds.clear();
        lastMessageId = 0;
        app?.classList.add('group-mode');
        groupView.hidden = false;
        normalMessages.hidden = true;
        normalComposer.hidden = false;
        if (sharedInput) sharedInput.placeholder = '메시지를 입력하세요 · AI를 부르려면 @AI로 시작';
        setGroupStatus('');
        groupTitle.textContent = group.name;
        groupSubtitle.textContent = `${group.member_count || 1}명 참여 중 · @AI로 AI를 부를 수 있습니다.`;
        inviteAgain.hidden = !group.is_owner;
        groupMessages.replaceChildren();
        renderGroupsFromActive();
        try {
            await pollGroup(true);
        } catch (error) {
            setGroupStatus(error.message);
        }
        pollTimer = setInterval(() => {
            if (document.visibilityState === 'visible' && activeGroup) {
                void pollGroup(false).catch((error) => setGroupStatus(error.message));
            }
        }, 2000);
        sharedInput?.focus();
    }

    function renderGroupsFromActive() {
        roomList.querySelectorAll('.group-room-button').forEach((button) => {
            const matches = Number(button.dataset.roomId) === Number(activeGroup?.id);
            button.classList.toggle('active', matches);
            button.setAttribute('aria-current', String(matches));
        });
    }

    async function pollGroup(initial) {
        if (!activeGroup || pollInFlight) return;
        pollInFlight = true;
        const requestedGroupId = activeGroup.id;
        try {
            const overlapCursor = Math.max(0, lastMessageId - 20);
            const url = initial
                ? `/api/groups/${activeGroup.id}/messages`
                : `/api/groups/${activeGroup.id}/messages?after_id=${overlapCursor}`;
            const result = await apiFetch(url);
            if (!activeGroup || Number(activeGroup.id) !== Number(requestedGroupId)) return;
            setGroupStatus('');
            if (initial) groupMessages.replaceChildren();
            const shouldFollowMessages = initial || isNearBottom(groupMessages);
            let appendedMessage = false;
            (result.messages || []).forEach((message) => {
                if (appendMessageOnce(message)) appendedMessage = true;
            });
            updateAiStatus(result.active_jobs || []);
            if (result.group) {
                activeGroup = result.group;
                groupTitle.textContent = result.group.name;
                groupSubtitle.textContent = `${result.group.member_count}명 참여 중 · @AI로 AI를 부를 수 있습니다.`;
                inviteAgain.hidden = !result.group.is_owner;
                const row = Array.from(roomList.querySelectorAll('.group-room-item'))
                    .find(item => Number(item.dataset.roomId) === Number(result.group.id));
                const rowName = row?.querySelector('.group-room-name');
                if (rowName && rowName.textContent !== result.group.name) {
                    rowName.textContent = result.group.name;
                    const openButton = row.querySelector('.group-room-button');
                    if (openButton) openButton.title = result.group.name;
                }
            }
            if (initial || (appendedMessage && shouldFollowMessages)) {
                groupMessages.scrollTop = groupMessages.scrollHeight;
            }
        } finally {
            pollInFlight = false;
        }
    }

    function appendMessageOnce(message) {
        const id = Number(message.id);
        if (seenMessageIds.has(id)) return false;
        seenMessageIds.add(id);
        lastMessageId = Math.max(lastMessageId, id);
        groupMessages.querySelector('.group-chat-empty')?.remove();
        const row = document.createElement('article');
        row.className = `group-message ${message.is_me ? 'own' : 'other'} ${message.sender_type === 'ai' ? 'ai' : 'user'}`;
        const sender = document.createElement('div');
        sender.className = 'group-message-sender';
        sender.textContent = message.sender_name;
        const body = document.createElement('div');
        body.className = 'group-message-body';
        body.textContent = message.content;
        row.append(sender, body);
        const attachments = Array.isArray(message.attachments) ? message.attachments : [];
        if (attachments.length) {
            const attachmentList = document.createElement('div');
            attachmentList.className = 'group-message-attachments';
            attachments.forEach((attachment) => {
                const id = Number(attachment?.id);
                if (!Number.isSafeInteger(id) || id <= 0) return;
                const url = `/api/groups/attachments/${encodeURIComponent(id)}`;
                const link = document.createElement('a');
                link.className = 'group-message-attachment';
                link.href = url;
                link.target = '_blank';
                link.rel = 'noopener noreferrer';
                link.textContent = `▧ ${attachment.name || '첨부파일'}`;
                if (String(attachment.mime_type || '').startsWith('image/') && attachment.mime_type !== 'image/svg+xml') {
                    const image = document.createElement('img');
                    image.className = 'group-message-attachment-image';
                    image.src = url;
                    image.alt = attachment.name || '첨부 이미지';
                    image.loading = 'lazy';
                    image.addEventListener('error', () => image.remove(), { once: true });
                    attachmentList.append(image);
                }
                attachmentList.append(link);
            });
            if (attachmentList.childElementCount) row.append(attachmentList);
        }
        if (message.sender_type === 'ai' && message.model_name) {
            const model = document.createElement('div');
            model.className = 'group-message-model';
            model.textContent = String(message.model_name).toUpperCase();
            row.append(model);
        }
        const indicator = groupMessages.querySelector('.group-ai-status');
        if (indicator) indicator.before(row);
        else groupMessages.append(row);
        return true;
    }

    function isNearBottom(element, threshold = 96) {
        return element.scrollHeight - element.scrollTop - element.clientHeight <= threshold;
    }

    function updateAiStatus(jobs) {
        let indicator = groupMessages.querySelector('.group-ai-status');
        const emptyState = groupMessages.querySelector('.group-chat-empty');
        if (!jobs.length) {
            indicator?.remove();
            if (!groupMessages.querySelector('.group-message') && !emptyState) {
                const empty = document.createElement('p');
                empty.className = 'group-chat-empty';
                empty.textContent = '메시지를 보내 대화를 시작해 보세요.';
                groupMessages.append(empty);
            } else if (groupMessages.querySelector('.group-message')) {
                emptyState?.remove();
            }
            return;
        }
        emptyState?.remove();
        if (!indicator) {
            indicator = document.createElement('p');
            indicator.className = 'group-ai-status';
            groupMessages.append(indicator);
        }
        indicator.textContent = 'AI가 답변을 작성하고 있습니다. 메시지는 계속 보낼 수 있습니다.';
    }

    async function sendGroupChatMessage({ message, model, models, attachment, imageGeneration } = {}) {
        if (!activeGroup) throw new Error('그룹 대화방을 먼저 선택해 주세요.');
        const text = String(message || '').trim();
        if (!text && !attachment) return;
        const groupMessage = imageGeneration
            ? (/^@AI\b/i.test(text) ? text : `@AI 이미지 생성 요청: ${text}`)
            : text;
        const fileInfo = attachment ? {
            name: attachment.name,
            mime_type: attachment.type || '',
            data: await convertFileToDataUrl(attachment),
        } : null;
        await apiFetch(`/api/groups/${activeGroup.id}/messages`, {
            method: 'POST',
            body: JSON.stringify({
                message: groupMessage,
                model: model || modelSelect?.value || 'gpt',
                models: models || [model || modelSelect?.value || 'gpt'],
                attachment: fileInfo,
            }),
        });
        setGroupStatus('');
        await pollGroup(false);
    }

    function convertFileToDataUrl(file) {
        return new Promise((resolve, reject) => {
            const reader = new FileReader();
            reader.onload = () => resolve(String(reader.result || ''));
            reader.onerror = () => reject(new Error('첨부파일을 읽지 못했습니다.'));
            reader.readAsDataURL(file);
        });
    }

    function closeGroupChat() {
        sessionStorage.removeItem('isf_active_group_id');
        setSidebarMode(false);
        activeGroup = null;
        clearInterval(pollTimer);
        pollTimer = null;
        app?.classList.remove('group-mode');
        groupView.hidden = true;
        normalMessages.hidden = false;
        normalComposer.hidden = false;
        if (sharedInput) sharedInput.placeholder = defaultPlaceholder;
        setGroupStatus('');
    }

    window.closeGroupChatView = closeGroupChat;
    window.isGroupChatActive = () => Boolean(activeGroup);
    window.sendGroupChatMessage = sendGroupChatMessage;
})();
