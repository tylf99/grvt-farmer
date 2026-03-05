
document.addEventListener('DOMContentLoaded', function () {
    const modeBtns = document.querySelectorAll('#modeGroup button');
    const sideBtns = document.querySelectorAll('#sideGroup button');
    const injectBtn = document.getElementById('btnInject');
    const statusDiv = document.getElementById('status');

    let selectedMode = 'OPEN';
    let selectedSide = 'LONG';

    modeBtns.forEach(btn => {
        btn.addEventListener('click', () => {
            modeBtns.forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            selectedMode = btn.dataset.val;
        });
    });

    sideBtns.forEach(btn => {
        btn.addEventListener('click', () => {
            sideBtns.forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            selectedSide = btn.dataset.val;
        });
    });

    injectBtn.addEventListener('click', async () => {
        statusDiv.textContent = 'Injecting...';

        // Get active tab
        const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });

        if (!tab) {
            statusDiv.textContent = 'No active tab found';
            return;
        }

        // Send message to content script
        chrome.tabs.sendMessage(tab.id, {
            action: 'INJECT_PRICE',
            mode: selectedMode,
            side: selectedSide
        }, (response) => {
            if (chrome.runtime.lastError) {
                statusDiv.textContent = 'Error: Content script not loaded';
            } else if (response && response.success) {
                statusDiv.textContent = 'Success!';
                setTimeout(() => { statusDiv.textContent = 'Ready'; }, 2000);
            } else {
                statusDiv.textContent = 'Failed: ' + (response ? response.error : 'Unknown');
            }
        });
    });
});
