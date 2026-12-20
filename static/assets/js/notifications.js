document.addEventListener('DOMContentLoaded', () => {
    const root = document.querySelector('[data-notification-root]');
    if (!root) return;

    const trigger = root.querySelector('[data-notifications-trigger]');
    const dialog = root.querySelector('#notifications-dialog');
    const list = root.querySelector('[data-notification-list]');
    const count = root.querySelector('[data-notification-count]');
    const readForm = root.querySelector('[data-notification-read-form]');
    const status = root.querySelector('[data-notification-status]');
    const toast = root.querySelector('[data-notification-toast]');
    let unreadCount = Number(count?.textContent.trim()) || 0;
    let toastTimer;

    const updateUnreadCount = (value) => {
        unreadCount = value;
        if (count) {
            count.textContent = unreadCount > 99 ? '99+' : String(unreadCount);
            count.hidden = unreadCount === 0;
        }
        trigger?.setAttribute(
            'aria-label',
            `Notifications${unreadCount ? `, ${unreadCount} unread` : ''}`
        );
    };

    const addNotification = (notification) => {
        if (!list) return;
        const item = document.createElement('a');
        item.className = 'shared-notification-item is-unread';
        item.href = notification.url;
        item.dataset.notificationItem = '';
        item.dataset.notificationId = String(notification.id);

        const message = document.createElement('p');
        message.textContent = notification.message;
        item.append(message);

        const time = document.createElement('time');
        time.dateTime = notification.created_at;
        const createdAt = new Date(notification.created_at);
        time.textContent = Number.isNaN(createdAt.getTime())
            ? 'Just now'
            : createdAt.toLocaleString();
        item.append(time);

        list.querySelector('[data-notification-empty]')?.remove();
        list.prepend(item);
        updateUnreadCount(unreadCount + 1);
        const markReadButton = readForm?.querySelector('button');
        if (markReadButton) markReadButton.hidden = false;
        if (status) {
            status.textContent = `New notification: ${notification.message}`;
            status.hidden = false;
        }
        if (toast) {
            toast.href = notification.url;
            toast.textContent = notification.message;
            toast.hidden = false;
            window.clearTimeout(toastTimer);
            toastTimer = window.setTimeout(() => {
                toast.hidden = true;
            }, 8000);
        }
    };

    if (trigger && dialog) {
        trigger.addEventListener('click', () => {
            dialog.showModal();
        });
    }

    if (readForm) {
        readForm.addEventListener('submit', async (event) => {
            event.preventDefault();
            const csrfToken = readForm.querySelector('[name="csrfmiddlewaretoken"]')?.value;
            if (!csrfToken) {
                if (status) {
                    status.textContent = 'Could not mark notifications as read. Reload the page and try again.';
                    status.hidden = false;
                }
                return;
            }

            try {
                const response = await fetch(readForm.action, {
                    method: 'POST',
                    credentials: 'same-origin',
                    body: new FormData(readForm),
                    headers: {
                        'Accept': 'application/json',
                        'X-CSRFToken': csrfToken,
                    },
                });
                if (!response.ok) {
                    throw new Error(`Notification update failed with status ${response.status}.`);
                }
                const result = await response.json();
                if (!result.success) {
                    throw new Error('The server did not confirm the notification update.');
                }

                updateUnreadCount(result.unread_count);
                root.querySelectorAll('.shared-notification-item.is-unread')
                    .forEach((item) => item.classList.remove('is-unread'));
                readForm.querySelector('button').hidden = true;
                if (status) {
                    status.textContent = 'Notifications marked as read.';
                    status.hidden = false;
                }
            } catch (error) {
                if (status) {
                    status.textContent = 'Could not mark notifications as read. Please try again.';
                    status.hidden = false;
                }
            }
        });
    }

    const websocketPath = root.dataset.websocketPath;
    if (!websocketPath) return;
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const websocketUrl = `${protocol}//${window.location.host}${websocketPath}`;
    let retryDelay = 1000;
    let reconnectTimer;
    let socket;
    let shouldReconnect = true;

    const connect = () => {
        socket = new WebSocket(websocketUrl);
        socket.addEventListener('open', () => {
            retryDelay = 1000;
        });
        socket.addEventListener('message', (event) => {
            const notification = JSON.parse(event.data);
            if (notification.type === 'notification') addNotification(notification);
        });
        socket.addEventListener('close', () => {
            if (!shouldReconnect) return;
            reconnectTimer = window.setTimeout(connect, retryDelay);
            retryDelay = Math.min(retryDelay * 2, 30000);
        });
    };

    connect();
    window.addEventListener('pagehide', () => {
        shouldReconnect = false;
        window.clearTimeout(reconnectTimer);
        window.clearTimeout(toastTimer);
        socket?.close();
    }, { once: true });
});
