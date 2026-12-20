document.addEventListener('DOMContentLoaded', () => {
    document.querySelectorAll('[data-booking-chat]').forEach((page) => {
        const form = page.querySelector('[data-chat-form]');
        const input = page.querySelector('[data-chat-input]');
        const sendButton = page.querySelector('[data-chat-send]');
        const messages = page.querySelector('[data-chat-messages]');
        const emptyState = page.querySelector('[data-chat-empty]');
        const status = page.querySelector('[data-chat-status]');
        const error = page.querySelector('[data-chat-error]');
        const details = page.closest('[data-chat-details]');
        const seenMessageIds = new Set(
            Array.from(messages.querySelectorAll('[data-message-id]'))
                .map((element) => element.dataset.messageId)
        );
        const websocketProtocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
        let socket = null;

        const setStatus = (text) => {
            status.textContent = text;
        };

        const appendMessage = (message) => {
            const messageId = String(message.id);
            if (seenMessageIds.has(messageId)) return;
            seenMessageIds.add(messageId);

            const article = document.createElement('article');
            article.className = 'booking-chat-message';
            article.dataset.messageId = messageId;
            if (String(message.sender_id) === page.dataset.userId) {
                article.classList.add('is-own');
            }

            const metadata = document.createElement('div');
            metadata.className = 'booking-chat-message-meta';
            const sender = document.createElement('strong');
            sender.textContent = message.sender;
            const time = document.createElement('time');
            const date = new Date(message.created_at);
            time.dateTime = message.created_at;
            time.textContent = new Intl.DateTimeFormat(undefined, {
                dateStyle: 'medium',
                timeStyle: 'short'
            }).format(date);
            metadata.append(sender, time);

            const text = document.createElement('p');
            text.textContent = message.text;
            article.append(metadata, text);
            messages.append(article);
            if (emptyState) emptyState.hidden = true;
            messages.scrollTop = messages.scrollHeight;
        };

        const connect = () => {
            if (socket) return;
            setStatus('Connecting…');
            socket = new WebSocket(
                `${websocketProtocol}//${window.location.host}${page.dataset.websocketPath}`
            );

            socket.addEventListener('open', () => {
                setStatus('Connected');
                sendButton.disabled = false;
            });

            socket.addEventListener('message', (event) => {
                let payload;
                try {
                    payload = JSON.parse(event.data);
                } catch {
                    error.textContent = 'Received an unreadable chat update.';
                    error.hidden = false;
                    return;
                }

                if (payload.type === 'error') {
                    error.textContent = payload.message;
                    error.hidden = false;
                } else if (payload.type === 'message') {
                    error.hidden = true;
                    appendMessage(payload);
                }
            });

            socket.addEventListener('close', () => {
                sendButton.disabled = true;
                setStatus('Disconnected. Refresh this page to reconnect.');
            });

            socket.addEventListener('error', () => {
                setStatus('Could not connect to chat. Check your connection and refresh.');
            });
        };

        if (details) {
            details.addEventListener('toggle', () => {
                if (details.open) connect();
            });
            if (details.open) connect();
        } else {
            connect();
        }

        form.addEventListener('submit', (event) => {
            event.preventDefault();
            const text = input.value.trim();
            if (!text) return;
            if (!socket || socket.readyState !== WebSocket.OPEN) {
                error.textContent = 'Chat is connecting. Please wait before sending.';
                error.hidden = false;
                return;
            }

            error.hidden = true;
            socket.send(JSON.stringify({ text }));
            input.value = '';
            input.focus();
        });
    });
});
